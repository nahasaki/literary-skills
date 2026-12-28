#!/usr/bin/env python3
"""Compare translated chapters with the source, unit by unit.

    check.py WORK            one status line per chapter
    check.py WORK CHAPTER    details for one chapter

Errors (exit code 1): units missing, added or out of order, empty lines, broken markup, lost links,
anchors or images, letters foreign to the target language.
Notices need a human eye: changed italics, text left in the source language, mixed alphabets, and so on.
"""
import argparse
import collections
import re
import unicodedata

import epublib as lib


def anchors(markup):
    """Tags that must survive: links, anchors, images. Order is free, wording of alt and title too."""
    out = collections.Counter()
    for m in lib.TAG.finditer(markup):
        for name in ("id", "href", "src", "xlink:href"):
            value = lib.attr(m[0], name)
            if value is not None:
                out[f"{lib.local(m[2])} {name}={value}"] += 1
    return out


def names(markup):
    return collections.Counter(lib.local(m[2]) for m in lib.TAG.finditer(markup) if not m[1])


def words(text):
    return re.findall(r"[^\W\d_]+(?:['’ʼ-][^\W\d_]+)*", text)


def copied(source, target, size=4):
    """A run of source words standing unchanged in the translation."""
    s, t = [w.lower() for w in words(source)], [w.lower() for w in words(target)]
    grams = {tuple(s[i:i + size]) for i in range(len(s) - size + 1)}
    return next((" ".join(t[i:i + size]) for i in range(len(t) - size + 1) if tuple(t[i:i + size]) in grams), None)


def script(char):
    return unicodedata.name(char, "?").split()[0]


def compare(project, source, target):
    """(errors, notices, dropped) for one chapter."""
    errors, notices, dropped = [], [], []
    src, tgt = lib.read_rows(source), lib.read_rows(target)
    a, b = [r[0] for r in src], [r[0] for r in tgt]
    if a != b:
        lost, extra = [k for k in a if k not in set(b)], [k for k in b if k not in set(a)]
        twice = [k for k, n in collections.Counter(b).items() if n > 1]
        for title, found in (("missing units", lost), ("units not in the source", extra), ("repeated units", twice)):
            if found:
                errors.append(f"{title}: {', '.join(found)}")
        if not (lost or extra or twice):
            errors.append("units are out of order")
    original = {r[0]: r for r in src}
    for key, tag, text in tgt:
        if key not in original:
            continue
        _, stag, stext = original[key]
        if tag != stag:
            errors.append(f"{key}: tag changed from {stag!r} to {tag!r}")
        if text == lib.DROP:
            dropped.append(f"{key}: {lib.plain(stext)[:80]}")
            continue
        if not text:
            errors.append(f"{key}: empty")
            continue
        label = project.label(stag)
        if lib.SPLIT in text and (label.startswith("~") or label.split("/")[0].split(".")[0] not in ("p", "div")):
            errors.append(f"{key}: {lib.SPLIT} works only in a paragraph, not in <{label}>")
        for part in text.split(lib.SPLIT):
            if not part.strip():
                errors.append(f"{key}: empty paragraph around {lib.SPLIT}")
            elif problem := lib.balance_error(part):
                errors.append(f"{key}: {problem}")
        if anchors(stext) != anchors(text):
            diff = (anchors(stext) - anchors(text)) + (anchors(text) - anchors(stext))
            errors.append(f"{key}: link, anchor or image changed: {', '.join(diff)}")
        elif names(stext) != names(text):
            show = lambda c: " ".join(f"{k}×{n}" for k, n in sorted(c.items())) or "none"
            notices.append(f"{key}: inline markup {show(names(stext))} -> {show(names(text))}")
        p, q = lib.plain(stext), lib.plain(text)
        if bad := sorted(set(q) & set(project.forbidden)):
            errors.append(f"{key}: letters foreign to '{project.target_lang}': {' '.join(bad)}")
        if ".@" in label:
            pass                            # marked as another language in the original: may well stay as it is
        elif len(words(p)) > 2 and p == q:
            notices.append(f"{key}: identical to the source")
        elif run := copied(p, q):
            notices.append(f"{key}: source words left: {run}")
        mixed = [w for w in words(q) if len({script(c) for c in w if c.isalpha()} & {"LATIN", "CYRILLIC", "GREEK"}) > 1]
        if mixed:
            notices.append(f"{key}: mixed alphabets: {', '.join(mixed)}")
        if p.count("?") != q.count("?") and {"?"} & set(p + q):
            notices.append(f"{key}: question marks {p.count('?')} -> {q.count('?')}")
        if odd := re.search(r" {2,}|,,|(?<![.?!])\.\.(?!\.)|\s[,.;:!?](?!\.)|\"", re.sub(r"<[^>]+>", "", text)):
            notices.append(f"{key}: check spacing or punctuation near {odd[0]!r}")
    return errors, notices, dropped


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("chapter", nargs="?")
    a = ap.parse_args()
    project = lib.Project(a.work)
    failed = False
    if a.chapter:
        source, target = project.chapter(a.chapter)
        if not target.exists():
            lib.die(f"{target} does not exist yet")
        errors, notices, dropped = compare(project, source, target)
        for title, found in (("ERRORS", errors), ("notices", notices), ("dropped on purpose", dropped)):
            print(f"{title}: {len(found)}")
            print("".join(f"  {x}\n" for x in found), end="")
        failed = bool(errors)
    else:
        for source in project.chapters():
            target = project.root / "target" / source.name
            words_ = sum(len(lib.plain(r[2]).split()) for r in lib.read_rows(source))
            state = "not translated"
            if target.exists():
                errors, notices, dropped = compare(project, source, target)
                failed |= bool(errors)
                edits = len(list(target.parent.glob(target.name + ".before-edit-*")))
                state = (f"{'ERRORS ' + str(len(errors)) if errors else 'ok'}, {len(notices)} notices"
                         f"{', ' + str(len(dropped)) + ' dropped' if dropped else ''}, corrections applied: {edits or 'none'}")
            print(f"{source.name:<44}{words_:>7} words  {state}")
    raise SystemExit(failed)


if __name__ == "__main__":
    main()
