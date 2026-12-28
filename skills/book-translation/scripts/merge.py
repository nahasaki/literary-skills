#!/usr/bin/env python3
"""Join a compact draft with the ids and tags of the source chapter.

    merge.py WORK CHAPTER [--force]

Reads WORK/draft/NN*.txt (all parts, in name order):

    @3              document number from the ids (or @package)
    1 Translated text of unit 3:1
    2 Translated text of unit 3:2

Units without letters, such as '* * *', are copied from the source and may be left out. A picture with an
alternative text is not such a unit: write its <img> tag with the alt translated. Nothing is written unless every
source unit is translated exactly once. An existing target file is not replaced: it may contain edits.
"""
import argparse
import re
import statistics

import epublib as lib


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("chapter")
    ap.add_argument("--force", action="store_true", help="replace the target file, losing edits made in it")
    a = ap.parse_args()
    project = lib.Project(a.work)
    source, target = project.chapter(a.chapter)
    if target.exists() and not a.force:
        lib.die(f"{target} exists; edit it with apply_notes.py, or pass --force to start over from the draft")
    drafts = sorted(p for p in (project.root / "draft").glob("*.txt") if re.match(source.name.split("-")[0] + r"(?!\d)", p.name))
    if not drafts:
        lib.die(f"no draft/{source.name.split('-')[0]}*.txt")
    lines, errors, current = {}, [], None
    for d in drafts:
        for i, line in enumerate(d.read_text("utf-8").split("\n"), 1):
            line = line.strip()
            if not line:
                continue
            if m := re.fullmatch(r"@(\w+)", line):
                current = m[1]
                continue
            m = re.match(r"(\d+)\s+(.+)", line)
            if not m or current is None:
                errors.append(f"{d.name}:{i}: expected '@document' or 'number text': {line[:60]!r}")
            elif f"{current}:{m[1]}" in lines:
                errors.append(f"{d.name}:{i}: {current}:{m[1]} is translated twice")
            else:
                lines[f"{current}:{m[1]}"] = m[2]
    out, ratios = [], []
    for key, tag, text in lib.read_rows(source):
        if not lib.has_letters(lib.plain(text)) and "<img" not in text:
            out.append([key, tag, lines.pop(key, text)])
        elif key in lines:
            out.append([key, tag, lines.pop(key)])
            if len(text) > 120:
                ratios.append((len(lib.plain(out[-1][2])) / max(1, len(lib.plain(text))), key))
        else:
            errors.append(f"missing: {key}" + (" (a picture: write its <img> tag with the alt translated)" if not lib.plain(text) else ""))
    errors += [f"no such unit in the source: {k}" for k in lines]
    if errors:
        print("\n".join(errors))
        documents = list(dict.fromkeys(k.split(":")[0] for k, _, _ in lib.read_rows(source)))
        if any(k.split(":")[0] not in documents for k in lines):
            print(f"the ids of {source.name} need these headers in the draft: " + " ".join("@" + d for d in documents))
        lib.die(f"{len(errors)} problems, nothing written")
    lib.write_rows(target, out)
    print(f"wrote {target}: {len(out)} units")
    if len(ratios) > 5:
        mid = statistics.median(r for r, _ in ratios)
        odd = [f"{k} ({r / mid:.2f})" for r, k in ratios if not 0.7 < r / mid < 1.4]
        print(f"length against source: median {mid:.2f}; reread these, something may be lost or added:", ", ".join(odd) or "none")


if __name__ == "__main__":
    main()
