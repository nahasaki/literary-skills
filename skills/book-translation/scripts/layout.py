#!/usr/bin/env python3
"""Find and repair layout damage typical of converted EPUBs. Run it on the built translation.

    layout.py BOOK.epub                                   report only
    layout.py BOOK.epub OUT.epub --join 4-6,8-9           glue documents 4..6 and 8..9 into one file each
    layout.py BOOK.epub OUT.epub --link-contents 2        turn plain contents lines of document 2 into links

Numbers are the positions printed by the report (reading order, from 0). Text is never altered.
"""
import argparse
import collections
import html
import io
import posixpath
import re
import zipfile

import epublib as lib

BIG = 300_000   # bytes; older readers struggle with larger documents


def sizes(book):
    return {d: len(book.zip.read(d)) for d in book.docs}


def report(book):
    toc = book.toc()
    linked = collections.defaultdict(list)
    for _, label, path, _ in toc:
        linked[path].append(label)
    guide = {book.resolve(book.opf, e.get("href"))[0] for e in book.package.iter() if lib.local(e.tag) == "reference"}
    labels = {t[1].casefold(): t for t in toc}
    size, groups, group, before = sizes(book), [], [], None
    print(" n   bytes  units  document")
    for i, d in enumerate(book.docs):
        raw = book.text(d)
        units = lib.scan(raw)
        title = " / ".join(linked.get(d, [])[:2])
        print(f"{i:>2} {size[d]:>7} {len(units):>6}  {posixpath.basename(d)}{'  <- ' + title if title else ''}")
        heading = units and (re.match(r"h[1-6]", units[0].label) or re.search(r"title|chapter|heading", units[0].label, re.I)
                             or re.search(r"<h[1-6]\b", raw[:units[0].start], re.I))
        loose = [u for u in units if lib.plain(u.text).casefold() in labels and "<a " not in raw[max(0, u.outer[0]):u.outer[1]]]
        if len(loose) > 2 and len(loose) * 2 > len(units):
            print(f"      contents page without links: {len(loose)} lines match menu entries (--link-contents {i})")
        for u in units:
            text = lib.plain(u.text)
            if re.fullmatch(r"(?:\d+[\s,.]+){4,}\d+", text):
                print(f"      unit {i}:{u.n} looks like a printer's key: {text}")
        joins = before is not None and d in book.spine and d not in linked and d not in guide and units and not heading \
            and size[book.docs[before[0]]] > 0.3 * max(size.values())       # cutters fill a file up before starting the next
        if joins:
            group = group or [before[0]]
            group.append(i)
            tail, head = lib.plain(before[1][-1].text)[-50:], lib.plain(units[0].text)[:50]
            print(f"      no menu entry, no heading: continues {before[0]}?  ...{tail} | {head}...")
        else:
            groups += [group] if group else []
            group = []
        before = (i, units) if units and d in book.spine else None
    groups += [group] if group else []
    if not groups:
        print("\nno signs of chapters cut by size")
    if groups:
        print("\nPossible size-based cuts. Read both sides of each cut first: a dedication, a copyright page or an"
              "\nafterword also lacks a menu entry and must stay separate. Candidates:\n  --join " + ",".join(f"{g[0]}-{g[-1]}" for g in groups))
        for g in groups:
            if (total := sum(size[book.docs[i]] for i in g)) > BIG:
                print(f"  {g[0]}-{g[-1]} would make {total} bytes; old readers prefer files under {BIG}, so join it in two parts cut at a scene break")
    fonts = [n for n in book.names if n.lower().endswith((".otf", ".ttf", ".woff", ".woff2"))]
    if fonts:
        print(f"\nembedded fonts: {', '.join(map(posixpath.basename, fonts))}")
    if not toc:
        print("\nno navigation at all")


def relink(raw, doc, moved, ids):
    """Point links at joined documents to their new place. moved: old path -> (new path, anchor)."""
    base = moved.get(doc, (doc,))[0]
    def fix(m):
        path, frag = lib.Book.resolve(doc, html.unescape(m[3]))
        if path is None or (path not in moved and path != base):
            return m[0]
        frag = ids.get((path, frag), frag)
        if path in moved:
            new, anchor = moved[path]
            frag = frag or anchor
        else:
            new = path
        link = ("" if new == base and frag else posixpath.relpath(new, posixpath.dirname(base) or ".").replace(" ", "%20")) + ("#" + frag if frag else "")
        return f"{m[1]}{m[2]}{html.escape(link)}{m[2]}"
    return re.sub(r"""(\s(?:href|src)\s*=\s*)(["'])([^"']*)\2""", fix, raw)


def join(book, files, groups):
    moved, ids, plan = {}, {}, []
    for a, b in groups:
        docs = book.docs[a:b + 1]
        if not 0 <= a < b < len(book.docs) or any(d not in book.spine for d in docs):
            lib.die(f"cannot join {a}-{b}")
        if any(d in moved or d in [p[0] for p in plan] for d in docs):
            lib.die("groups overlap")
        if len({posixpath.dirname(d) for d in docs}) > 1:
            lib.die(f"{a}-{b}: documents are in different folders")
        seen = set(re.findall(r"""\sid\s*=\s*["']([^"']+)""", files[docs[0]]))
        for k, d in enumerate(docs[1:], a + 1):
            moved[d] = (docs[0], f"joined-{k}")
            for i in re.findall(r"""\sid\s*=\s*["']([^"']+)""", files[d]):
                new = i
                while new in seen:
                    new += f"-{k}"
                seen.add(new)
                ids[d, i] = new
        plan.append(docs)
    targets = set()
    for name, raw in files.items():
        for h in re.findall(r"""\shref\s*=\s*["']([^"']*)["']""", raw):
            path, frag = lib.Book.resolve(name, html.unescape(h))
            if path in moved and not frag and name != book.opf:
                targets.add(path)
    for d in moved:
        files[d] = re.sub(r"""(\sid\s*=\s*)(["'])([^"']+)\2""", lambda m: f"{m[1]}{m[2]}{ids[d, m[3]]}{m[2]}", files[d])
    opf = files.pop(book.opf)
    files.update({name: relink(raw, name, moved, ids) for name, raw in files.items() if not name.endswith(".css")})
    for docs in plan:
        first = files[docs[0]]
        opening = re.search(r"<body\b[^>]*>", first)[0]
        for d in docs[1:]:
            raw = files.pop(d)
            a, b = lib.body_range(raw)
            inner, body = raw[a:b].strip("\n"), re.search(r"<body\b[^>]*>", raw)[0]
            if lib.without_id(body) != lib.without_id(opening) and lib.attr(body, "class"):
                inner = f'<div class="{html.escape(lib.attr(body, "class"))}">\n{inner}\n</div>'
            anchor = f'<div id="{moved[d][1]}"></div>\n' if d in targets else ""
            if old := lib.attr(body, "id"):
                anchor += f'<div id="{old}"></div>\n'
            end = first.rfind("</body")
            first = first[:end].rstrip("\n") + "\n" + anchor + inner + "\n" + first[end:]
            for extra in re.findall(r"<link\b[^>]*>|<style\b.*?</style>", raw[:raw.index("<body")], re.S):
                if extra not in first:
                    first = first.replace("</head>", extra + "\n</head>", 1)
        files[docs[0]] = first
    gone = {i for i, p in book.href.items() if p in moved}
    opf = re.sub(r"<(?:opf:)?item\b[^>]*?/>\s*", lambda m: "" if lib.attr(m[0], "id") in gone else m[0], opf)
    opf = re.sub(r"<(?:opf:)?itemref\b[^>]*?/>\s*", lambda m: "" if lib.attr(m[0], "idref") in gone else m[0], opf)
    files[book.opf] = relink(opf, book.opf, moved, ids)
    return moved


def link_contents(book, raw, doc):
    """Wrap contents lines whose text equals a menu label in links to the same place."""
    todo = collections.defaultdict(list)
    for _, label, path, frag in book.toc():
        todo[label.casefold()].append((path, frag))
    edits, missed = [], []
    for u in lib.scan(raw):
        text = lib.plain(u.text)
        if not todo[text.casefold()] or "<a" in u.text:
            missed.append(text)
            continue
        path, frag = todo[text.casefold()].pop(0)
        link = posixpath.relpath(path, posixpath.dirname(doc) or ".").replace(" ", "%20") + ("#" + frag if frag else "")
        edits.append((u.start, u.end, f'<a href="{html.escape(link)}" style="color:inherit;text-decoration:none">{raw[u.start:u.end]}</a>'))
    for start, end, new in reversed(edits):
        raw = raw[:start] + new + raw[end:]
    print(f"contents: {len(edits)} lines linked; left as they were: {missed}")
    return raw


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("epub")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--join", default="")
    ap.add_argument("--link-contents", type=int, metavar="N")
    a = ap.parse_args()
    book = lib.Book(a.epub)
    if not a.out:
        return report(book)
    if not a.join and a.link_contents is None:
        lib.die("nothing to do: give --join or --link-contents")
    text = [n for n in book.names if n in book.docs or n in (book.opf, book.ncx) or n.lower().endswith((".xhtml", ".html", ".htm"))]
    files = {n: book.text(n) for n in text}
    if a.link_contents is not None:
        d = book.docs[a.link_contents]
        files[d] = link_contents(book, files[d], d)
    moved = {}
    if a.join:
        moved = join(book, files, [tuple(map(int, (g + "-" + g).split("-")[:2])) for g in a.join.split(",")])
        print(f"joined {len(moved)} documents into the ones before them")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype", (2000, 1, 1, 0, 0, 0)), "application/epub+zip", zipfile.ZIP_STORED)
        for name in book.names:
            if name != "mimetype" and name not in moved:
                z.writestr(zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0)), lib.encode(files[name]) if name in files else book.zip.read(name), zipfile.ZIP_DEFLATED)
    with open(a.out, "wb") as f:
        f.write(buffer.getvalue())
    print(f"wrote {a.out}; now run verify.py on it")


if __name__ == "__main__":
    main()
