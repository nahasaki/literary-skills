#!/usr/bin/env python3
"""Check a finished EPUB against the original and the translated lines. Works after layout.py too.

    verify.py WORK TRANSLATED.epub [--no-external]

The text is read again with an XML parser, not with the code that built the book:
- everything visible in the original is present in source/, so extraction lost nothing;
- everything in target/ is present in the new book, in order, and nothing else is;
- the number of every kind of element is what the splits and drops account for;
- the container, manifest, reading order, menu and all internal links are sound.
If calibre or epubcheck is installed, its checker runs on both books; new problems are listed, inherited ones are summed up.
"""
import argparse
import collections
import json
import pathlib
import posixpath
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import epublib as lib
from check import compare

SKIP = {"script", "style", "svg", "math"}


def squeeze(text):
    return "".join(text.split())


def body(book, doc):
    root = lib.parse_xml(book.text(doc))
    return next(e for e in root.iter() if lib.local(e.tag) == "body")


def visible(e):
    """Text of an element without scripts and drawings. Comments have no string tag."""
    if not isinstance(e.tag, str) or lib.local(e.tag) in SKIP:
        return e.tail or ""
    return (e.text or "") + "".join(map(visible, e)) + (e.tail or "")


def census(root):
    out = collections.Counter()
    def walk(e):
        for c in e:
            if isinstance(c.tag, str):
                out[lib.local(c.tag)] += 1
                if lib.local(c.tag) not in SKIP:
                    walk(c)
    walk(root)
    return out


def tags(markup):
    markup = re.sub(r"<(script|style|svg|math)\b.*?</\1\s*>", r"<\1/>", markup, flags=re.S | re.I)
    return collections.Counter(lib.local(m[2]) for m in lib.TAG.finditer(markup) if not m[1])


def line_text(markup):
    return squeeze(lib.plain(markup))


def difference(a, b):
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return f"expected ...{a[max(0, i - 30):i + 40]!r}, found ...{b[max(0, i - 30):i + 40]!r}"


def structure(book, err):
    z = book.zip
    if z.testzip():
        err("damaged zip")
    first = z.infolist()[0]
    if (first.filename, first.compress_type, book.read(first)) != ("mimetype", 0, b"application/epub+zip"):
        err("'mimetype' must be the first entry, uncompressed")
    if len(set(z.namelist())) != len(z.namelist()):
        err("repeated file names in the zip")
    for n in book.names:
        if n.endswith((".xhtml", ".html", ".htm", ".opf", ".ncx", ".xml", ".svg")):
            try:
                lib.parse_xml(book.text(n))
            except ET.ParseError as e:
                err(f"{n}: not well-formed: {e}")
            if named := sorted(set(lib.NAMED.findall(re.sub(r"<!--.*?-->", "", book.text(n), flags=re.S)))):
                err(f"{n}: named entities, strict readers stop there: {', '.join(named)}")
    hrefs = list(book.href.values())
    disk = {n for n in book.names if not n.startswith("META-INF/")} - {"mimetype", book.opf}
    for n in sorted(set(hrefs) - disk):
        err(f"in the manifest but not in the file: {n}")
    unlisted = sorted(disk - set(hrefs))
    if len(hrefs) != len(set(hrefs)):
        err("a file is listed twice in the manifest")
    if len(book.items) != sum(lib.local(e.tag) == "item" for e in book.package.iter()):
        err("repeated ids in the manifest")
    for e in book.package.iter():
        if lib.local(e.tag) == "itemref" and e.get("idref") not in book.items:
            err(f"reading order names an unknown item {e.get('idref')}")
    ids = {}
    for d in book.docs:
        found = [v for e in lib.parse_xml(book.text(d)).iter() for k, v in e.attrib.items() if lib.local(k) == "id" or k == "name" and lib.local(e.tag) == "a"]
        real = [e.get("id") for e in lib.parse_xml(book.text(d)).iter() if e.get("id")]
        ids[d] = set(found)
        for i, n in collections.Counter(real).items():
            if n > 1:
                err(f"{d}: id {i} is used {n} times")
    broken = set()
    for n in [*book.docs, book.ncx, book.opf]:
        for e in lib.parse_xml(book.text(n)).iter() if n else []:
            for k, v in e.attrib.items():
                if lib.local(k) in ("href", "src"):
                    path, frag = book.resolve(n, v)
                    if path and (path not in book.names or frag and path in ids and frag not in ids[path]):
                        broken.add((posixpath.basename(n), v))
    return broken, unlisted


def external(original, translated, note):
    """Problems reported for the translation but not for the original."""
    calibre = shutil.which("calibre-debug") or "/Applications/calibre.app/Contents/MacOS/calibre-debug"
    ran = []
    def fresh(name, messages):
        before, after = messages(original), messages(translated)
        new, old = after - before, after & before
        ran.append(name)
        if old:
            note(f"{name}: {sum(old.values())} problems come from the original: " + "; ".join(sorted({text for _, text in old})[:8]))
        for (level, text), n in sorted(new.items()):
            note(f"{name}: {level}: {text}" + (f" (×{n})" if n > 1 else ""))
    if pathlib.Path(calibre).exists():
        code = ("import sys,json;from calibre.ebooks.oeb.polish.container import get_container;"
                "from calibre.ebooks.oeb.polish.check.main import run_checks;"
                "from calibre.ebooks.oeb.polish.check.base import CRITICAL,ERROR;"
                "row=lambda e,bad=(CRITICAL,ERROR):['error' if e.level in bad else 'warning',e.msg];"
                "print('RESULT'+json.dumps(list(map(row,run_checks(get_container(sys.argv[-1],tweak_mode=True))))))")
        def messages(path):
            r = subprocess.run([calibre, "-c", code, str(path)], capture_output=True, text=True, timeout=900)
            line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")), None)
            if line is None:
                raise RuntimeError((r.stderr or r.stdout)[-300:])
            return collections.Counter(map(tuple, json.loads(line[6:])))
        try:
            fresh("calibre", messages)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            note(f"calibre's checker did not run: {e}")
    if checker := shutil.which("epubcheck"):
        def messages(path):
            r = subprocess.run([checker, str(path)], capture_output=True, text=True, timeout=900)
            return collections.Counter((m[1].lower(), m[2]) for m in re.finditer(r"^(ERROR|FATAL|WARNING)\(([\w-]+)\)", r.stdout + r.stderr, re.M))
        fresh("epubcheck", messages)
    return ran


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("epub")
    ap.add_argument("--no-external", action="store_true")
    a = ap.parse_args()
    project = lib.Project(a.work)
    old, new = lib.Book(project.epub), lib.Book(a.epub)
    errors, notices, dropped = [], [], []
    err, note = errors.append, notices.append

    source, target, rows = {}, {}, 0
    for path in project.chapters():
        translated = project.root / "target" / path.name
        for r in lib.read_rows(path):
            source[r[0]] = r
        if not translated.exists():
            err(f"not translated: {path.name}")
            target |= {r[0]: r for r in lib.read_rows(path)}
            continue
        e, n, d = compare(project, path, translated)
        errors += [f"{path.name}: {x}" for x in e]
        dropped += d
        if n:
            note(f"{path.name}: {len(n)} notices, read them with: check.py {a.work} {path.name.split('-')[0]}")
        target |= {r[0]: r for r in lib.read_rows(translated)}

    # Expected text and elements, document by document
    keys = collections.defaultdict(list)
    for k in source:
        if not k.startswith("package:"):
            i, n = k.split(":")
            keys[int(i)].append((int(n), k))
    expected = {"text": {}, "census": {}}
    splits = 0
    for i, d in enumerate(old.docs):
        mine = [k for _, k in sorted(keys[i])]
        root = body(old, d)
        seen, listed = squeeze(visible(root)), "".join(line_text(source[k][2]) for k in mine)
        if seen != listed:
            err(f"{d}: text in the original is missing from source/: {difference(seen, listed)}")
        count = census(root)
        text = []
        for k in mine:
            label = project.label(source[k][1])
            chain = [x.split(".")[0] for x in label.lstrip("~").split("/")]
            t = target.get(k, [k, "", ""])[2]
            count.subtract(tags(source[k][2]))
            if t == lib.DROP:
                if not label.startswith("~") and chain[0] in lib.DROPPABLE:
                    count.subtract(chain)
                continue
            count.update(tags(t))
            for _ in range(t.count(lib.SPLIT)):
                count.update(chain)
                splits += 1
            text.append(line_text(t.replace(lib.SPLIT, " ")))
            rows += 1
        expected["text"][d], expected["census"][d] = "".join(text), +count
    # Found
    apart = [d for d in old.docs if d not in old.spine]         # nav document outside the reading order
    streams = [([d for d in old.docs if d not in apart], [d for d in new.docs if d in new.spine])] + [([d], [d]) for d in apart]
    for was, now in streams:
        now = [d for d in now if d in new.docs]
        want, have = "".join(expected["text"][d] for d in was), "".join(squeeze(visible(body(new, d))) for d in now)
        if want != have:
            err(f"text of the new book differs from target/: {difference(want, have)}")
        cw, ch = sum((expected["census"][d] for d in was), collections.Counter()), sum((census(body(new, d)) for d in now), collections.Counter())
        for k in sorted(cw.keys() | ch.keys()):
            if cw[k] != ch[k]:
                text = f"<{k}> elements: expected {cw[k]}, found {ch[k]}"
                (note if k in ("a", "div") and ch[k] > cw[k] else err)(text + (" (links or wrappers added by layout.py?)" if k in ("a", "div") else ""))
    for d in new.docs:
        if lib.SPLIT in visible(body(new, d)):
            err(f"{d}: a {lib.SPLIT} is left in the text")

    # Package
    broken, unlisted = structure(new, err)
    was_broken = structure(old, lambda _: None)
    for doc, link in sorted(broken):
        (note if (doc, link) in was_broken[0] else err)(f"broken link in {doc}: {link}" + (" (also in the original)" if (doc, link) in was_broken[0] else ""))
    for n in unlisted:
        (note if n in was_broken[1] else err)(f"not in the manifest: {n}")
    if [d for d in old.spine if d in new.spine] != new.spine:
        note("the reading order has other documents than the original")
    if new.language != project.target_lang:
        err(f"book language is {new.language!r}")
    if len(new.toc()) != len(old.toc()):
        err(f"menu entries: {len(old.toc())} -> {len(new.toc())}")
    if new.ncx and new.uid and new.uid not in new.text(new.ncx):
        note("the identifier in the NCX differs from the package")
    labels = {lib.plain(r[2]).casefold(): lib.plain(target[k][2]) for k, r in source.items() if k.startswith("package:")}
    for k, r in source.items():
        t = lib.plain(target.get(k, r)[2])
        want = labels.get(lib.plain(r[2]).casefold())
        if want and not k.startswith("package:") and t.casefold() != want.casefold() and target[k][2] != lib.DROP:
            note(f"{k}: '{t}' in the text, '{want}' in the menu or metadata")

    ran = [] if a.no_external else external(project.epub, a.epub, note)
    pages = sum(not k.startswith("package:") for k in source)
    print(f"{pages} units in the original - {len(dropped)} dropped + {splits} splits = {rows + splits} expected in the new book; "
          f"{len(source) - pages} lines of metadata and menu")
    for title, found in (("dropped on purpose", dropped), ("notices", notices), ("ERRORS", errors)):
        if found:
            print(f"{title}:\n" + "\n".join(f"  {x}" for x in found))
    print("external checkers: " + (", ".join(ran) or "none; install calibre or epubcheck for a full format check"))
    print("FAILED" if errors else "OK")
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
