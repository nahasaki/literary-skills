#!/usr/bin/env python3
"""Cut an EPUB into aligned chapter files and create the working folder.

    extract.py BOOK.epub WORK --to uk [--from en] [--depth 1]

Writes WORK/project.json and WORK/source/NN-name.txt with one unit per line: 'file:n|tag| inner html'.
'file' is the position of the document in the reading order, 'n' the unit's position in that document.
An empty tag means ordinary body text. 00-package.txt holds metadata, menu labels and page titles.
The EPUB itself is only read.
"""
import argparse
import collections
import json
import os
import pathlib
import re
import unicodedata
import xml.etree.ElementTree as ET

import epublib as lib


def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:32].strip("-") or "part"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("epub")
    ap.add_argument("work")
    ap.add_argument("--to", required=True, help="target language code, e.g. uk")
    ap.add_argument("--from", dest="source", help="source language code; default: the one declared in the book")
    ap.add_argument("--depth", type=int, default=1, help="menu level that starts a new chapter file (default 1)")
    ap.add_argument("--force", action="store_true", help="replace an existing source/ folder")
    a = ap.parse_args()
    work = pathlib.Path(a.work)
    if any((work / "target").glob("*.txt")) and not a.force:
        lib.die(f"{work} already holds translated chapters; extracting again may change ids (use --force if you mean it)")
    book = lib.Book(a.epub)
    source_lang = a.source or book.language
    if not source_lang:
        lib.die("the book does not declare its language; pass --from")

    raws, units, problems = [], [], []
    for d in book.docs:
        raw = book.text(d)
        try:
            lib.parse_xml(raw)
        except ET.ParseError as e:
            problems.append(f"{d}: {e}")
        raws.append(raw)
        units.append(lib.scan(raw, source_lang))
    if problems:
        lib.die("not well-formed XHTML, repair the book first (for example, convert EPUB to EPUB with calibre):\n  " + "\n  ".join(problems))
    total = sum(map(len, units))
    if not total:
        lib.die("no text found; a book made of page images needs OCR first")
    common = collections.Counter(u.label for us in units for u in us).most_common(1)[0][0]

    # Chapter boundaries: where the menu points.
    index = {d: i for i, d in enumerate(book.docs)}
    spine = [i for i, d in enumerate(book.docs) if d in book.spine]
    starts = {}
    for depth, label, path, frag in book.toc():
        if depth > a.depth or path not in index or index[path] not in spine:
            continue
        i, n = index[path], 1
        if frag:
            m = re.search(r"""\s(?:id|name)\s*=\s*["']""" + re.escape(frag) + r"""["']""", raws[i])
            if m:
                n = next((u.n for u in units[i] if u.end > m.start()), len(units[i]) + 1)
        starts.setdefault((i, n), label)
    if not starts:
        print("WARNING: no usable menu; every document becomes its own chapter")
        starts = {(i, 1): pathlib.PurePosixPath(book.docs[i]).stem for i in spine}
    starts.setdefault((spine[0], 1), "front matter")
    outside = [i for i in range(len(book.docs)) if i not in spine]       # nav document outside the reading order

    package = {}
    for name, _, _, text, kind in lib.package_strings(book):
        package.setdefault(text, [])
        if kind not in package[text]:
            package[text].append(kind)
    files = [("package", [[f"package:{n}", "+".join(k), " ".join(t.split())] for n, (t, k) in enumerate(package.items(), 1)])]
    ordered = [(i, u) for i in spine for u in units[i]]
    marks = sorted(starts)
    for k, mark in enumerate(marks):
        stop = marks[k + 1] if k + 1 < len(marks) else (len(book.docs) + 1, 0)
        rows = [[f"{i}:{u.n}", "" if u.label == common else u.label, u.text] for i, u in ordered if mark <= (i, u.n) < stop]
        if rows:
            files.append((starts[mark], rows))
    rows = [[f"{i}:{u.n}", "" if u.label == common else u.label, u.text] for i in outside for u in units[i]]
    if rows:
        files.append(("navigation", rows))
    assert sum(len(r) for _, r in files[1:]) == total

    source = work / "source"
    source.mkdir(parents=True, exist_ok=True)
    for old in source.glob("*.txt"):
        old.unlink()
    for folder in ("draft", "target", "editor"):
        (work / folder).mkdir(exist_ok=True)
    width = max(2, len(str(len(files) - 1)))
    print(f"{'file':<44}{'units':>7}{'words':>8}")
    for k, (label, rows) in enumerate(files):
        name = f"{k:0{width}d}-{slug(label)}.txt"
        lib.write_rows(source / name, rows)
        words = sum(len(lib.plain(r[2]).split()) for r in rows)
        note = "  <- long, consider --depth %d" % (a.depth + 1) if words > 40000 else ""
        print(f"{name:<44}{len(rows):>7}{words:>8}{note}")
        if any(len(r[2]) > 8000 for r in rows):
            print("  WARNING: a unit longer than 8000 characters; paragraphs may be marked with <br/> only")
    (work / "project.json").write_text(json.dumps({
        "epub": os.path.relpath(pathlib.Path(a.epub).resolve(), work.resolve()),
        "source_lang": source_lang, "target_lang": a.to, "common_label": common,
        "forbidden_letters": lib.FORBIDDEN.get(a.to.split("-")[0].lower(), "")}, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"\n{total} units in {len(book.docs)} documents, {source_lang} -> {a.to}; body text is <{common}>")
    if book.images:
        print(f"{len(book.images)} pictures; text inside them is not extracted, so look at them:")
        print("  " + "\n  ".join(book.images[:20]) + (f"\n  and {len(book.images) - 20} more" if len(book.images) > 20 else ""))
    if any(re.search(r"<(?:\w+:)?svg\b.*?<(?:\w+:)?text\b", r, re.S) for r in raws):
        print("WARNING: there is text inside SVG drawings; it is not extracted")


if __name__ == "__main__":
    main()
