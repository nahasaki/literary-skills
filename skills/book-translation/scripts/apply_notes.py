#!/usr/bin/env python3
"""Apply accepted editor notes, or any 'id|old|new' corrections, to a translated chapter.

    apply_notes.py WORK CHAPTER NOTES DECISIONS     editor notes, after the translator has judged each one
    apply_notes.py WORK CHAPTER FIXES               plain corrections, lines 'id|old|new'

NOTES has lines 'id|exact old text|suggested text|reason'. DECISIONS lists only what is not taken as is:

    -3:14|start of the quoted old text              rejected (without the quote: all notes on that unit)
    3:20|exact old text|my own wording              replaces the note that quotes the same old text, or adds a correction
    # comment

An empty DECISIONS file means that every note was checked against the source and accepted.
Old text must occur exactly once in its unit. If anything cannot be applied, nothing is written.
The previous version is kept next to the chapter as '.before-edit-N'.
"""
import argparse
import pathlib
import shutil

import epublib as lib


def lines(path):
    return [l for l in pathlib.Path(path).read_text("utf-8").split("\n") if l.strip() and not l.startswith("#")]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("chapter")
    ap.add_argument("notes")
    ap.add_argument("decisions", nargs="?")
    a = ap.parse_args()
    project = lib.Project(a.work)
    _, target = project.chapter(a.chapter)
    problems, notes, rejected, own = [], [], [], []
    for l in lines(a.notes):
        p = l.split("|")
        if len(p) < 3:
            problems.append(f"unreadable note: {l[:80]}")
        elif len(p) > 3 and a.decisions is None:
            lib.die("these are editor notes: check each against the source and pass a decisions file (empty if all are accepted)")
        elif len(p) > 4:
            problems.append(f"too many '|' in note: {l[:80]}")
        else:
            notes.append(p[:3])
    for l in lines(a.decisions) if a.decisions else []:
        p = l.split("|")
        if l.startswith("-"):
            rejected.append((p[0][1:].strip(), p[1] if len(p) > 1 else ""))
        elif len(p) == 3:
            own.append(p)
        else:
            problems.append(f"unreadable decision: {l[:80]}")
    for key, start in rejected:
        if not any(n[0] == key and n[1].startswith(start) for n in notes):
            problems.append(f"rejection matches no note: {key}|{start}")
    replaced = {(k, old) for k, old, _ in own}
    kept = [n for n in notes if (n[0], n[1]) not in replaced and not any(n[0] == k and n[1].startswith(s) for k, s in rejected)]
    rows = lib.read_rows(target)
    index = {r[0]: r for r in rows}
    for key, old, new in kept + own:
        count = index[key][2].count(old) if key in index and old else 0
        if count != 1:
            problems.append(f"{key}: old text found {count} times: {old[:80]}" if key in index else f"no such unit: {key}")
        else:
            index[key][2] = index[key][2].replace(old, new)
    if problems:
        print("\n".join(problems))
        lib.die(f"{len(problems)} problems, nothing written")
    n = 1
    while (backup := target.with_name(f"{target.name}.before-edit-{n}")).exists():
        n += 1
    shutil.copy2(target, backup)
    lib.write_rows(target, rows)
    print(f"notes {len(notes)}: accepted {len(kept)}, rejected {len(notes) - len(kept) - sum((n[0], n[1]) in replaced for n in notes)}; own wording {len(own)}. Backup: {backup.name}")
    print("Copies made with render.py are now out of date")


if __name__ == "__main__":
    main()
