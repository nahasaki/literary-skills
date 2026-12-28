#!/usr/bin/env python3
"""Put the translated units back into a copy of the EPUB.

    build.py WORK OUT.epub [--fonts auto|keep|drop] [--cover IMAGE] [--partial]

Only the units, the book language, the identifier and unusable fonts change, and named entities such as &nbsp;
become numbers; every other byte of markup, styles and images is copied. The original file is only read.

--fonts auto   remove embedded fonts that lack letters used in the translation (default). Converted books
               usually embed subsets holding only the characters of the original.
--cover        replace the cover image with a file of the same type.
--partial      leave untranslated chapters in the source language, for a look at the first chapter in a reader.
"""
import argparse
import collections
import io
import pathlib
import re
import struct
import uuid
import zipfile

import epublib as lib

FONT = (".otf", ".ttf", ".woff", ".woff2")
MAX_FONT_BYTES = 64_000_000
MAX_FONT_RANGES = 100_000       # in all tables together; the largest real fonts stay far below


def font_ranges(data):
    """Code point ranges covered by a TrueType/OpenType font, or None if it cannot be read (woff, obfuscated, damaged).

    Fonts come from untrusted files, so ranges are compared, never expanded.
    """
    try:
        if data[:4] not in (b"\0\1\0\0", b"OTTO", b"true"):
            return None
        tables = {data[12 + 16 * i:16 + 16 * i]: struct.unpack(">II", data[20 + 16 * i:28 + 16 * i])
                  for i in range(struct.unpack(">H", data[4:6])[0])}
        base = tables[b"cmap"][0]
        count = struct.unpack(">H", data[base + 2:base + 4])[0]
        ranges, seen = [], set()
        for i in range(count):
            platform, _, offset = struct.unpack(">HHI", data[base + 4 + 8 * i:base + 12 + 8 * i])
            t = base + offset
            if platform not in (0, 3) or t in seen:
                continue
            seen.add(t)
            kind = struct.unpack(">H", data[t:t + 2])[0]
            if kind == 4:
                n = struct.unpack(">H", data[t + 6:t + 8])[0] // 2
                if len(ranges) + n > MAX_FONT_RANGES:
                    return None
                ends = struct.unpack(f">{n}H", data[t + 14:t + 14 + 2 * n])
                begins = struct.unpack(f">{n}H", data[t + 16 + 2 * n:t + 16 + 4 * n])
                ranges += zip(begins, ends)
            elif kind == 12:
                groups = struct.unpack(">I", data[t + 12:t + 16])[0]
                if len(ranges) + groups > MAX_FONT_RANGES:
                    return None
                ranges += [struct.unpack(">II", data[t + 16 + 12 * g:t + 24 + 12 * g]) for g in range(groups)]
        return ranges or None
    except (struct.error, KeyError):
        return None


def useless_fonts(book, text, mode):
    """{font path: reason} for the fonts to remove."""
    if mode == "keep":
        return {}
    letters = collections.Counter(c for c in text if c.isalpha())
    needed = {c for c, n in letters.items() if n >= max(1, sum(letters.values()) * 0.0005)}
    out = {}
    for name in book.names:
        if not name.lower().endswith(FONT):
            continue
        if mode == "drop":
            out[name] = "removed on request"
            continue
        readable = name not in book.obfuscated and book.zip.getinfo(name).file_size <= MAX_FONT_BYTES
        ranges = font_ranges(book.zip.read(name)) if readable else None
        missing = sorted(c for c in needed if not any(a <= ord(c) <= b for a, b in ranges or ()))
        if ranges is None:
            out[name] = "coverage cannot be read (compressed, obfuscated or damaged font)"
        elif missing:
            out[name] = f"no glyphs for {len(missing)} letters: {''.join(missing[:12])}"
    return out


def drop_font_faces(css, name, removed):
    def rule(m):
        urls = [lib.Book.resolve(name, u.strip(" '\""))[0] for u in re.findall(r"url\(([^)]*)\)", m[0])]
        return "" if urls and all(u in removed or u is None for u in urls) and any(u in removed for u in urls) else m[0]
    return re.sub(r"@font-face\s*\{[^}]*\}\s*", rule, css)


def set_language(raw, old, new):
    """Retag the language of the book; passages marked as another language keep their mark."""
    raw = re.sub(r"""(\s(?:xml:)?lang\s*=\s*)(["'])""" + re.escape(old.split("-")[0]) + r"(?:[-_]\w+)*\2", rf"\1\g<2>{new}\2", raw, flags=re.I)
    def root(m):
        tag = m[0]
        for name in ("xml:lang", "lang"):
            if not re.search(r"\s" + name + r"\s*=", tag):
                tag = tag[:-1] + f' {name}="{new}">'
        return tag
    return re.sub(r"<html\b[^>]*>", root, raw, count=1)


def fill(unit, text):
    """(start, end, replacement) for one unit."""
    if text == lib.DROP:
        if unit.whole and unit.element in lib.DROPPABLE:
            return (*unit.outer, "")
        return unit.start, unit.end, ""
    parts = [p.strip() for p in text.split(lib.SPLIT)]
    if len(parts) == 1:
        return unit.start, unit.end, parts[0]
    if not unit.whole or unit.element not in ("p", "div"):
        lib.die(f"{lib.SPLIT} in a <{unit.element}> that cannot be split: {text[:60]}")
    tags = unit.opening
    closing = "".join(f"</{lib.TAG.match(t)[2]}>" for t in reversed(tags))
    return unit.start, unit.end, (closing + "\n" + "".join(map(lib.without_id, tags))).join(parts)


def splice(raw, edits):
    for start, end, new in sorted(edits, reverse=True):
        raw = raw[:start] + new + raw[end:]
    return raw


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("out")
    ap.add_argument("--fonts", choices=("auto", "keep", "drop"), default="auto")
    ap.add_argument("--cover")
    ap.add_argument("--partial", action="store_true")
    a = ap.parse_args()
    project = lib.Project(a.work)
    book, out = lib.Book(project.epub), pathlib.Path(a.out)
    if out.resolve() == project.epub:
        lib.die("the output must be a new file, not the original")

    source, target, absent = {}, {}, []
    for path in project.chapters():
        rows = {r[0]: r[2] for r in lib.read_rows(path)}
        source |= rows
        translated = project.root / "target" / path.name
        if translated.exists():
            target |= {r[0]: r[2] for r in lib.read_rows(translated)}
        else:
            absent.append(path.name)
            target |= rows
    if absent and not a.partial:
        lib.die("not translated yet: " + ", ".join(absent) + " (use --partial for a preview)")
    if source.keys() != target.keys():
        lib.die("source/ and target/ hold different units, run check.py: " + ", ".join(sorted(source.keys() ^ target.keys())[:10]))
    for key, text in target.items():
        for part in text.split(lib.SPLIT):
            if text != lib.DROP and (not part.strip() or lib.balance_error(part)):
                lib.die(f"{key}: {lib.balance_error(part) or 'empty text'}; run check.py")

    # Page text
    edits, used = collections.defaultdict(list), set()
    for i, doc in enumerate(book.docs):
        for u in lib.scan(book.text(doc)):
            key = f"{i}:{u.n}"
            if source.get(key) != u.text.strip():
                lib.die(f"{key} differs from the EPUB; source/ was edited or extracted from another file")
            used.add(key)
            if target[key] != source[key]:
                edits[doc].append(fill(u, target[key]))
    # Metadata, menu labels, page titles
    numbers = {}
    for name, start, end, text, kind in lib.package_strings(book):
        key = f"package:{numbers.setdefault(text, len(numbers) + 1)}"
        used.add(key)
        new = target[key]
        if new == lib.DROP:
            lib.die(f"{key}: metadata and menu labels cannot be dropped")
        if new != source[key]:
            edits[name].append((start, end, new.replace('"', "&quot;") if kind in ("sort-key", "guide") else new))
    if used != set(source):
        lib.die("units without a place in the EPUB: " + ", ".join(sorted(set(source) - used)[:10]))

    new = {name: splice(book.text(name), e) for name, e in edits.items()}
    removed = useless_fonts(book, "".join(lib.plain(t) for t in target.values()), a.fonts)
    for name in book.names:
        if name in book.docs or name.lower().endswith((".xhtml", ".html", ".htm", ".css")):
            text = new.get(name) or book.text(name)
            if removed:
                text = drop_font_faces(text, name, removed)
            if name in book.docs:
                text = lib.numeric_entities(set_language(text, project.source_lang, project.target_lang))
            new[name] = text
    opf = new.get(book.opf) or book.text(book.opf)
    opf = re.sub(r"(<dc:language\b[^>]*>)[^<]*(</dc:language>)", rf"\g<1>{project.target_lang}\2", opf, count=1)
    opf = re.sub(r"<(?:opf:)?item\b[^>]*?/>\s*", lambda m: "" if book.resolve(book.opf, lib.attr(m[0], "href"))[0] in removed else m[0], opf)
    opf = re.sub(r"""(\sxml:lang\s*=\s*)(["'])""" + re.escape(project.source_lang.split("-")[0]) + r"(?:-\w+)*\2", rf"\1\g<2>{project.target_lang}\2", opf)
    ncx = (new.get(book.ncx) or book.text(book.ncx)) if book.ncx else None
    if ncx:
        ncx = re.sub(r"""(<(?:ncx:)?ncx\b[^>]*\sxml:lang\s*=\s*)(["'])[^"']*\2""", rf"\1\g<2>{project.target_lang}\2", ncx)
    # A translation is another book: with the old identifier, readers would mix up the two files.
    # Obfuscated fonts are keyed to the identifier, so it stays if such fonts stay.
    if book.uid and not (book.obfuscated - set(removed)):
        uid = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"translation:{project.target_lang}:{book.uid}"))
        opf = re.sub(r"(<dc:identifier\b[^>]*>\s*)" + re.escape(book.uid) + r"(\s*</dc:identifier>)", rf"\g<1>{uid}\2", opf, count=1)
        if ncx:
            ncx = re.sub(r"""(<(?:ncx:)?meta\b(?=[^>]*name=["']dtb:uid["'])[^>]*\scontent=["'])[^"']*""", rf"\g<1>{uid}", ncx)
    new[book.opf] = opf
    if ncx:
        new[book.ncx] = ncx

    cover = None
    if a.cover:
        items = book.items.items()
        meta = next((e.get("content") for e in book.package.iter() if lib.local(e.tag) == "meta" and e.get("name") == "cover"), None)
        cover = next((book.href[i] for i, e in items if "cover-image" in (e.get("properties") or "") or i == meta), None)
        if not cover:
            lib.die("the book does not name its cover image; replace the file by hand")
        kind = lambda p: pathlib.PurePath(p).suffix.lower().replace(".jpeg", ".jpg")
        if kind(cover) != kind(a.cover):
            lib.die(f"the cover must be a {kind(cover)} file, like {cover}")

    skip = set(removed) | {"mimetype"} | ({"META-INF/encryption.xml"} if book.obfuscated and book.obfuscated <= set(removed) else set())
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype", (2000, 1, 1, 0, 0, 0)), "application/epub+zip", zipfile.ZIP_STORED)
        for name in book.names:
            if name in skip:
                continue
            data = pathlib.Path(a.cover).read_bytes() if name == cover else lib.encode(new[name]) if name in new else book.zip.read(name)
            z.writestr(zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    out.write_bytes(buffer.getvalue())
    print(f"wrote {out}")
    for name, why in removed.items():
        print(f"font removed: {name}: {why}")
    if cover:
        print(f"cover replaced: {cover}. If the cover page states the image size (svg viewBox), check it")
    if absent:
        print(f"PARTIAL: {len(absent)} chapters are still in the source language")


if __name__ == "__main__":
    main()
