"""Shared EPUB and text helpers for the book-translation scripts. Standard library only.

A book is read as a list of XHTML documents in spine order. Every document is cut into
units: runs of text between block-level tags, normally one paragraph or heading each.
Offsets into the raw file are kept, so everything outside a unit is preserved verbatim.
"""
import html
import html.entities
import json
import pathlib
import posixpath
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass, field

SPLIT = "¶"          # inside a translated line: start a new paragraph here
DROP = "[[drop]]"    # a whole translated line: leave this source block out of the book

BLOCK = set("address article aside blockquote body caption center col colgroup dd details div dl dt "
            "fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 header hgroup hr li main nav ol p "
            "pre section summary table tbody td tfoot th thead tr ul".split())
OPAQUE = {"script", "style", "svg", "math"}
UNWRAP = {"span", "a", "font"}
DROPPABLE = {"p", "div", "li", "dt", "dd", "blockquote", "figcaption", "h1", "h2", "h3", "h4", "h5", "h6"}
XHTML_TYPES = {"application/xhtml+xml", "text/html", "application/x-dtbook+xml"}
FONT_OBFUSCATION = {"http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC"}
# Letters that must never appear in a text in the given language. Extend in project.json.
FORBIDDEN = {"uk": "ыэъёЫЭЪЁ", "be": "ищъИЩЪ", "bg": "ыэёіїєґЫЭЁІЇЄҐ"}

MAX_MEMBER = 256_000_000     # bytes of one unpacked file
MAX_BOOK = 1_000_000_000     # bytes of the whole unpacked book

ATTRS = r"""(?:[^<>"']|"[^"]*"|'[^']*')*?"""
TOKEN = re.compile(r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|<!DOCTYPE[^>\[]*(?:\[.*?\])?[^>]*>"
                   r"|<(?P<close>/?)(?P<name>[A-Za-z_][\w:.-]*)(?P<attrs>" + ATTRS + r")(?P<self>/?)>", re.S)
TAG = re.compile(r"<(/?)([A-Za-z_][\w:.-]*)(" + ATTRS + r")(/?)>", re.S)


def die(message):
    sys.exit(f"ERROR: {message}")


def local(name):
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1].lower()


def attr(tag, name):
    m = re.search(r"\s" + re.escape(name) + r"""\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag, re.S)
    return None if not m else html.unescape(m[1] if m[1] is not None else m[2])


def without_id(tag):
    return re.sub(r"""\s(?:xml:)?id\s*=\s*(?:"[^"]*"|'[^']*')""", "", tag, flags=re.S)


def plain(markup):
    """Visible text of a fragment, whitespace collapsed."""
    markup = re.sub(r"<(script|style|svg|math)\b.*?</\1\s*>", "", markup, flags=re.S | re.I)
    markup = re.sub(r"<!--.*?-->", "", markup, flags=re.S)
    markup = re.sub(r"<br\b[^>]*>", " ", markup, flags=re.I)
    return " ".join(html.unescape(TAG.sub("", markup)).split())


def has_letters(text):
    return any(c.isalpha() for c in text)


def decode(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    m = re.match(rb"""(?:\xef\xbb\xbf)?<\?xml[^>]*encoding=["']([\w-]+)["']""", data)
    return data.decode(m[1].decode() if m else "utf-8").removeprefix("\ufeff")


def encode(text):
    return re.sub(r"""(<\?xml[^>]*encoding=)(["'])[\w-]+\2""", r"\1\2utf-8\2", text, count=1).encode("utf-8")


NAMED = re.compile(r"&(?!(?:amp|lt|gt|quot|apos);)([A-Za-z][A-Za-z0-9]*);")


def numeric_entities(text):
    """&nbsp; and its kin as numbers: without a DOCTYPE strict readers stop at the named ones."""
    return NAMED.sub(lambda m: "".join(f"&#{ord(c)};" for c in html.entities.html5[m[1] + ";"])
                     if m[1] + ";" in html.entities.html5 else m[0], text)


def parse_xml(text):
    """ElementTree root. Named HTML entities, legal in XHTML, are resolved first."""
    return ET.fromstring(encode(numeric_entities(text)))


# --- units ---------------------------------------------------------------------------

@dataclass
class Unit:
    n: int
    start: int                 # offsets of the text that gets replaced
    end: int
    text: str
    element: str               # innermost block element
    label: str                 # "p.class/span.class"; "~" in front when the text shares its block with others
    whole: bool                # the unit is the only content of its element
    outer: tuple = (0, 0)      # offsets of the element itself
    opening: list = field(default_factory=list)   # opening tags of the element and of wrappers inside it


def tokens(raw, start, end):
    """Yield (kind, start, end, name): text, open, close, void or skip."""
    pos = start
    while pos < end:
        m = TOKEN.search(raw, pos, end)
        if not m:
            break
        if m.start() > pos:
            yield "text", pos, m.start(), ""
        if m["name"] is None:
            yield ("text" if m[0].startswith("<![CDATA[") else "skip"), m.start(), m.end(), ""
            pos = m.end()
            continue
        name = local(m["name"])
        if m["close"]:
            yield "close", m.start(), m.end(), name
        elif m["self"]:
            yield "void", m.start(), m.end(), name
        elif name in OPAQUE:
            depth, stop = 1, None
            for t in re.compile(r"<(/?)(?:[\w-]+:)?" + name + r"\b" + ATTRS + r"(/?)>", re.S | re.I).finditer(raw, m.end(), end):
                depth += -1 if t[1] else (0 if t[2] else 1)
                if depth == 0:
                    stop = t.end()
                    break
            stop = stop or end
            yield "opaque", m.start(), stop, name
            pos = stop
            continue
        else:
            yield "open", m.start(), m.end(), name
        pos = m.end()
    if pos < end:
        yield "text", pos, end, ""


def body_range(raw):
    a = re.search(r"<body\b" + ATTRS + r">", raw, re.S | re.I)
    b = raw.rfind("</body")
    return (a.end(), b) if a and b > 0 else (0, 0)


def describe(raw, tok, book_lang=""):
    tag = raw[tok[1]:tok[2]]
    cls, lang = attr(tag, "class"), attr(tag, "xml:lang") or attr(tag, "lang") or ""
    foreign = book_lang and lang and lang.split("-")[0].lower() != book_lang.split("-")[0].lower()
    return tok[3] + ("." + ".".join(cls.split()) if cls else "") + (f".@{lang}" if foreign else "")


def scan(raw, book_lang=""):
    """All translatable units of one XHTML document. With book_lang, labels show passages in other languages."""
    units, stack, run = [], [], []
    begin, end = body_range(raw)

    def flush(closing=None):
        nonlocal run
        if run:
            # A tag whose partner is outside the run (an inline element around blocks) cuts the run.
            opened, matched = [], {}
            for i, t in enumerate(run):
                if t[0] == "open":
                    opened.append(i)
                elif t[0] == "close" and opened and run[opened[-1]][3] == t[3]:
                    j = opened.pop()
                    matched[i], matched[j] = j, i
            piece, pieces = [], []
            for i, t in enumerate(run):
                if t[0] in ("open", "close") and i not in matched:
                    pieces.append(piece)
                    piece = []
                else:
                    piece.append((i, t))
            pieces.append(piece)
            for p in pieces:
                add(p, matched, len(pieces) == 1, closing)
        run = []

    def blank(t):
        return t[0] == "skip" or t[0] == "text" and not html.unescape(raw[t[1]:t[2]]).strip()

    def add(piece, matched, alone, closing):
        def trim():
            while piece and blank(piece[0][1]):
                piece.pop(0)
            while piece and blank(piece[-1][1]):
                piece.pop()
        trim()
        opening = []
        while len(piece) > 2 and piece[0][1][0] == "open" and piece[0][1][3] in UNWRAP and matched[piece[0][0]] == piece[-1][0]:
            opening.append(piece[0][1])
            piece.pop(0)
            piece.pop()
            trim()
        if not piece:
            return
        a, b = piece[0][1][1], piece[-1][1][2]
        chunk = raw[a:b]
        a += len(chunk) - len(chunk.lstrip())
        b -= len(chunk) - len(chunk.rstrip())
        chunk = raw[a:b]
        alt = any(has_letters(attr(t[0], k) or "") for t in TAG.finditer(chunk) for k in ("alt", "title"))
        if not plain(chunk) and not alt:
            return
        box = stack[-1] if stack else ("open", begin, begin, "body")
        whole = alone and closing is not None and box[3] != "body" and first_child
        label = ("" if whole else "~") + "/".join(describe(raw, t, book_lang) for t in [box] + opening)
        keep = any(t[3] == "pre" for t in stack)
        text = chunk.replace("\r\n", "\n").replace(SPLIT, "&#182;")
        text = text.replace("\n", "&#10;") if keep else re.sub(r"\s*\n\s*", " ", text)
        units.append(Unit(len(units) + 1, a, b, text, box[3], label, whole,
                          (box[1], closing[2]) if whole else (a, b), [raw[t[1]:t[2]] for t in [box] + opening]))

    first_child = False
    for t in tokens(raw, begin, end):
        if t[3] in BLOCK and t[0] in ("open", "close", "void"):
            if t[0] == "close":
                flush(t if stack and stack[-1][3] == t[3] else None)
                if stack and stack[-1][3] == t[3]:
                    stack.pop()
                first_child = False
            else:
                flush()
                if t[0] == "open":
                    stack.append(t)
                first_child = t[0] == "open"
        elif t[0] == "opaque" and t[3] in ("script", "style"):
            continue
        else:
            run.append(t)
    flush()
    return units


# --- package -------------------------------------------------------------------------

class Book:
    """Read-only view of an EPUB: package paths, documents in reading order, navigation."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        try:
            self.zip = zipfile.ZipFile(self.path)
        except (OSError, zipfile.BadZipFile) as e:
            die(f"{path}: not a readable EPUB ({e})")
        members = self.zip.infolist()
        if any(m.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for m in members):
            die(f"{path}: uses a compression method that EPUB does not allow")
        if any(m.file_size > MAX_MEMBER for m in members) or sum(m.file_size for m in members) > MAX_BOOK:
            die(f"{path}: unpacks to an unreasonable size")
        self.names = [n for n in self.zip.namelist() if not n.endswith("/")]
        if len(set(self.names)) != len(self.names):     # every copy would be read as the last one, past the limit above
            die(f"{path}: contains several files with the same name")
        self.obfuscated = self._encryption()
        root = parse_xml(self.text("META-INF/container.xml"))
        self.opf = next(e.get("full-path") for e in root.iter() if local(e.tag) == "rootfile")
        self.base = posixpath.dirname(self.opf)
        self.package = parse_xml(self.text(self.opf))
        find = lambda tag: [e for e in self.package.iter() if local(e.tag) == tag]
        self.version = self.package.get("version", "2.0")
        self.items = {e.get("id"): e for e in find("item")}
        self.href = {i: self.resolve(self.opf, e.get("href"))[0] for i, e in self.items.items()}
        self.language = next((e.text.strip() for e in find("language") if e.text), "")
        self.spine = [self.href[e.get("idref")] for e in find("itemref") if e.get("idref") in self.href]
        by_type = {self.href[i]: e.get("media-type") for i, e in self.items.items()}
        self.docs = [p for p in self.spine if by_type.get(p) in XHTML_TYPES and p in self.names]
        self.nav = next((self.href[i] for i, e in self.items.items() if "nav" in (e.get("properties") or "").split()), None)
        if self.nav and self.nav not in self.docs:
            self.docs.append(self.nav)          # not in the reading order, but its labels need translating
        self.ncx = next((p for p, t in by_type.items() if t == "application/x-dtbncx+xml"), None)
        self.images = [p for p, t in by_type.items() if (t or "").startswith("image/")]
        uid = self.package.get("unique-identifier")
        self.uid = next(((e.text or "").strip() for e in find("identifier") if e.get("id") == uid), "")

    def _encryption(self):
        if "META-INF/rights.xml" in self.names:
            die(f"{self.path}: the file is DRM-protected; this tool does not work with protected books")
        if "META-INF/encryption.xml" not in self.names:
            return set()
        found, algorithm = set(), None
        for e in parse_xml(self.text("META-INF/encryption.xml")).iter():
            if local(e.tag) == "encryptionmethod":
                algorithm = e.get("Algorithm")
            if local(e.tag) == "cipherreference":
                if algorithm not in FONT_OBFUSCATION:
                    die(f"{self.path}: the file is DRM-protected; this tool does not work with protected books")
                found.add(urllib.parse.unquote(e.get("URI")))
        return found

    def read(self, name):
        """Contents of one file. Use this, not zip.read(): a file may unpack to far more than its header says, and
        only sized reads stop at the declared size, which was checked when the book was opened."""
        parts = []
        try:
            with self.zip.open(name) as f:
                while part := f.read(1 << 20):
                    parts.append(part)
        except (zipfile.BadZipFile, zlib.error, EOFError) as e:
            die(f"{self.path}: {name} is damaged ({e})")
        return b"".join(parts)

    def text(self, name):
        return decode(self.read(name))

    @staticmethod
    def resolve(doc, href):
        """(path inside the zip, fragment) of a link found in doc; path is None for outside links."""
        parts = urllib.parse.urlsplit(href or "")
        if parts.scheme or parts.netloc:
            return None, ""
        path = urllib.parse.unquote(parts.path)
        return (posixpath.normpath(posixpath.join(posixpath.dirname(doc), path)) if path else doc,
                urllib.parse.unquote(parts.fragment))

    def toc(self):
        """Navigation as (depth, label, path, fragment), from the nav document or else the NCX."""
        out = []
        if self.nav:
            for nav in parse_xml(self.text(self.nav)).iter():
                kind = next((v for k, v in nav.attrib.items() if local(k) == "type"), "")
                if local(nav.tag) != "nav" or "toc" not in kind.split():
                    continue
                def walk(e, depth):
                    for c in e:
                        if local(c.tag) == "a" and c.get("href"):
                            out.append((depth, " ".join("".join(c.itertext()).split()), *self.resolve(self.nav, c.get("href"))))
                        walk(c, depth + (local(c.tag) == "ol"))
                walk(nav, 0)
        if not out and self.ncx:
            def walk(e, depth):
                for c in e:
                    if local(c.tag) == "navpoint":
                        label = next("".join(x.itertext()) for x in c if local(x.tag) == "navlabel")
                        src = next(x.get("src") for x in c if local(x.tag) == "content")
                        out.append((depth + 1, " ".join(label.split()), *self.resolve(self.ncx, src)))
                        walk(c, depth + 1)
            walk(next(e for e in parse_xml(self.text(self.ncx)).iter() if local(e.tag) == "navmap"), 0)
        return out


def package_strings(book):
    """Translatable strings outside the page text: (file, start, end, raw text, kind)."""
    out = []
    def grab(name, pattern, kind, group=1):
        raw = book.text(name)
        for m in re.finditer(pattern, raw, re.S):
            k = m["kind"] if kind is None else kind
            if has_letters(html.unescape(m[group])):
                a, b = m.span(group)
                s = raw[a:b]
                out.append((name, a + len(s) - len(s.lstrip()), b - len(s) + len(s.rstrip()), s.strip(), k))
    grab(book.opf, r"<(?P<kind>dc:(?:title|creator|description|subject))\b[^>]*>(?P<t>.*?)</(?P=kind)>", None, "t")
    grab(book.opf, r"""<dc:(?:creator|title)\b[^>]*\sopf:file-as=["'](.*?)["']""", "sort-key")
    grab(book.opf, r"""<(?:opf:)?meta\b[^>]*property=["']file-as["'][^>]*>(.*?)</""", "sort-key")
    grab(book.opf, r"""<(?:opf:)?meta\b(?=[^>]*name=["']calibre:(?:title_sort|series)["'])[^>]*\scontent=["'](.*?)["']""", "sort-key")
    grab(book.opf, r"""<(?:opf:)?reference\b[^>]*\stitle=["'](.*?)["']""", "guide")
    if book.ncx:
        grab(book.ncx, r"<(?:ncx:)?text\b[^>]*>(.*?)</(?:ncx:)?text>", "navigation")
    for d in book.docs:
        grab(d, r"<head\b(?:(?!</head>).)*?<title\b[^>]*>(.*?)</title>", "page-title")
    return out


# --- project folder --------------------------------------------------------------------

class Project:
    """Working folder: project.json, source/, draft/, target/, editor/, notes.md."""

    def __init__(self, folder):
        self.root = pathlib.Path(folder)
        config = self.root / "project.json"
        if not config.exists():
            die(f"{config} not found; run extract.py first")
        self.config = json.loads(config.read_text("utf-8"))
        self.source_lang, self.target_lang = self.config["source_lang"], self.config["target_lang"]
        self.common = self.config["common_label"]
        self.forbidden = self.config.get("forbidden_letters", "")

    @property
    def epub(self):
        return (self.root / self.config["epub"]).resolve()

    def chapters(self):
        return sorted((self.root / "source").glob("*.txt"))

    def chapter(self, number):
        found = [p for p in self.chapters() if p.name.split("-")[0] == str(number).zfill(len(p.name.split("-")[0]))]
        if len(found) != 1:
            die(f"no chapter {number} in {self.root / 'source'}")
        return found[0], self.root / "target" / found[0].name

    def label(self, tag):
        return tag or self.common


def read_rows(path):
    """Lines 'id|tag| text' as [id, tag, text]."""
    rows = []
    for i, line in enumerate(pathlib.Path(path).read_text("utf-8").split("\n"), 1):
        if not line.strip():
            continue
        parts = line.split("|", 2)
        if len(parts) != 3:
            die(f"{path}, line {i}: expected 'id|tag| text', got {line[:60]!r}")
        rows.append([parts[0].strip(), parts[1], parts[2].strip()])
    return rows


def write_rows(path, rows):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{i}|{tag}| {text}\n" for i, tag, text in rows), "utf-8")


def balance_error(markup):
    """Description of the first unbalanced inline tag, or None."""
    stack = []
    for m in TAG.finditer(markup):
        if m[4]:
            continue
        if not m[1]:
            stack.append(m[2])
        elif not stack or stack.pop() != m[2]:
            return f"unexpected </{m[2]}>"
    if stack:
        return f"<{stack[-1]}> is not closed"
    rest = TAG.sub("", re.sub(r"<!--.*?-->", "", markup, flags=re.S))
    if "<" in rest:
        return "bare '<', write &lt;"
    if re.search(r"&(?!(?:#\d+|#x[0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);)", rest):
        return "bare '&', write &amp;"
    return None
