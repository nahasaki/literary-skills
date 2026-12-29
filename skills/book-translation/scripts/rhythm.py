#!/usr/bin/env python3
"""Compare the rhythm of the sentences in source and translation. A prompt to reread, never an error.

    rhythm.py WORK            one line per chapter; before translation, the rhythm of the source alone
    rhythm.py WORK CHAPTER    one chapter, with the paragraphs to look at first

Counted are the paragraphs without speech, because quotation marks and dashes make the borders of sentences in
dialogue uncertain; the view of one chapter shows the paragraphs with speech as well. The division into sentences
is approximate, and word counts need spaces between words, so for Chinese, Japanese or Thai only the sentences count.
"""
import argparse
import re

import epublib as lib
from check import words

SHORT = 5           # words; a sentence up to this length counts as short
ENOUGH = 30         # sentences; below this the figures of a chapter are chance
CLOSERS = "\"'”’»“)\\]"
ABBREVIATIONS = set("Mr Mrs Ms Dr Prof St Sgt Capt Lt Col Gen Rev Hr Fr Mme Mlle Sr Sra св вул ім див".split())
BREAK = re.compile(rf"(?<=[.!?…])[{CLOSERS}]*\s+|(?<=[。！？])[」』”]*")
SPEECH = re.compile(r"[“”\"«»„「『]|^\s*[—–―‒-]|(?:^|\s)‘(?=\S)")
FINISHED = re.compile(rf"[.!?…。！？:;,—–][{CLOSERS}」』]*$")

READING = f"""
How to read this. Word counts of two languages cannot be compared directly: a language without articles, or one that
leaves out pronouns, needs fewer words for the same sentence. Compare the direction, not the numbers, and only between
chapters of the same book. 'short' is the share of sentences of up to {SHORT} words; 'same' is the share of paragraphs of
several sentences that kept exactly as many as the source.
'reread' means that hardly any sentences were joined, or that more were divided. That may be right: read a few pages
aloud and decide by ear. There is no figure to reach, and joining sentences to move one makes the text worse."""


def abbreviated(text):
    """The full stop belongs to a title or an initial, not to the end of a sentence."""
    m = re.search(r"([^\W\d_]+)\.$", text)
    return bool(m) and (m[1] in ABBREVIATIONS or len(m[1]) == 1 and m[1].isupper() and m[1] != "I")


def sentences(text):
    """Lengths in words of the sentences of one paragraph."""
    out = []
    for part in text.split(lib.SPLIT):
        part, start = lib.plain(part), 0
        for m in BREAK.finditer(part):
            following = next((c for c in part[m.end():] if c.isalnum()), "")
            if following.islower() or abbreviated(part[:m.start()]):
                continue
            out.append(len(words(part[start:m.end()])))
            start = m.end()
        out.append(len(words(part[start:])))
    return [n for n in out if n]


def pairs(source, target=None):
    """(id, has speech, source sentences, translated sentences) for every paragraph that ends like a sentence."""
    translated = {r[0]: r[2] for r in lib.read_rows(target)} if target else {}
    for key, _, text in lib.read_rows(source):
        visible, new = lib.plain(text), translated.get(key, "")
        if FINISHED.search(visible) and sentences(text) and new != lib.DROP:
            yield key, bool(SPEECH.search(visible)), sentences(text), sentences(new)


def figures(lengths):
    n = max(1, len(lengths))
    return len(lengths), sum(lengths) / n, 100 * sum(x <= SHORT for x in lengths) / n


def summary(rows):
    a, b = [n for r in rows for n in r[2]], [n for r in rows for n in r[3]]
    count, mean, short = figures(a)
    if not b:
        return f"{count:>6}        {mean:>5.1f}         {short:>3.0f}%"
    count2, mean2, short2 = figures(b)
    ratio = count2 / max(1, count)
    several = [r for r in rows if len(r[2]) > 1]
    same = f"{100 * sum(len(r[2]) == len(r[3]) for r in several) / len(several):.0f}%" if several else "-"
    note = "  few sentences" if count < ENOUGH else "  reread" if ratio >= 0.95 else ""
    return (f"{count:>6} ->{count2:>5} {ratio:>5.2f}  {mean:>5.1f} ->{mean2:>5.1f}  {short:>3.0f}% ->{short2:>3.0f}%"
            f"  {same:>5}{note}")


def choppy(rows):
    """Paragraphs in which short sentences have multiplied, the worst first."""
    out = []
    for key, _, a, b in rows:
        old, new = sum(n <= SHORT for n in a), sum(n <= SHORT for n in b)
        if new >= 3 and new > old:
            out.append((old - new, key, f"{key}: short sentences {old} -> {new} (words {' '.join(map(str, a))} -> {' '.join(map(str, b))})"))
    return [text for _, _, text in sorted(out, key=lambda x: x[0])]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("chapter", nargs="?")
    a = ap.parse_args()
    project = lib.Project(a.work)
    head = f"{'sentences':>14} {'ratio':>7}  {'mean words':>14}  {'short':>12}  {'same':>5}"
    if a.chapter:
        source, target = project.chapter(a.chapter)
        rows = list(pairs(source, target if target.exists() else None))
        calm = [r for r in rows if not r[1]]
        print(f"{source.name}\n{'':<14}{head}")
        print(f"{'narration':<14}{summary(calm)}\n{'with speech':<14}{summary([r for r in rows if r[1]])}")
        found = choppy(calm)
        if found:
            print(f"look at these paragraphs first ({min(10, len(found))} of {len(found)}):")
            print("".join(f"  {x}\n" for x in found[:10]), end="")
    else:
        print(f"{'narration only':<34}{head}")
        for source in project.chapters():
            target = project.root / "target" / source.name
            rows = [r for r in pairs(source, target if target.exists() else None) if not r[1]]
            if rows:
                print(f"{source.name[:33]:<34}{summary(rows)}")
    print(READING)


if __name__ == "__main__":
    main()
