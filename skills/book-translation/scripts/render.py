#!/usr/bin/env python3
"""Render a translated chapter for reading.

    render.py WORK CHAPTER --editor     WORK/editor/NN.txt: '[id] text', no source text, for the blind editor
    render.py WORK CHAPTER              WORK/preview/NN-name.html: a clean page for the user
"""
import argparse
import html
import re

import epublib as lib

PAGE = """<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>:root{{color-scheme:light dark}}body{{max-width:38rem;margin:3rem auto;padding:0 1.2rem;font:1.12rem/1.62 Georgia,"Times New Roman",serif}}
h1,h2,h3{{text-align:center;font-weight:normal;margin:2rem 0}}p{{margin:0;text-indent:1.5em;hyphens:auto}}
h1+p,h2+p,h3+p,.break+p{{text-indent:0}}.break{{text-align:center;text-indent:0;margin:1.8rem 0}}.other{{text-indent:0;margin:.6rem 0}}</style></head>
<body>
{body}
</body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("chapter")
    ap.add_argument("--editor", action="store_true")
    a = ap.parse_args()
    project = lib.Project(a.work)
    _, target = project.chapter(a.chapter)
    rows = [r for r in lib.read_rows(target) if r[2] != lib.DROP]
    if a.editor:
        out = project.root / "editor" / f"{target.name.split('-')[0]}.txt"
        out.parent.mkdir(exist_ok=True)
        out.write_text("".join(f"[{k}] {t}\n" for k, _, t in rows), "utf-8")
        print(f"wrote {out}: {len(rows)} units")
        return
    body = []
    for _, tag, text in rows:
        text = re.sub(r"<img\b[^>]*>", lambda m: f"[{html.escape(lib.attr(m[0], 'alt') or lib.attr(m[0], 'src') or '')}]", text)
        text = text.replace("&#10;", "<br/>")
        element = project.label(tag).lstrip("~").split("/")[0].split(".")[0]
        if not any(c.isalnum() for c in lib.plain(text)):
            body.append(f'<p class="break">{text}</p>')
        elif re.fullmatch(r"h[1-6]", element):
            level = min(3, int(element[1]))
            body.append(f"<h{level}>{text}</h{level}>")
        else:
            cls = "" if not tag else ' class="other"'
            body += [f"<p{cls}>{part.strip()}</p>" for part in text.split(lib.SPLIT)]
    title = html.escape(lib.plain(rows[0][2])) if rows else target.stem
    out = project.root / "preview" / (target.stem + ".html")
    out.parent.mkdir(exist_ok=True)
    out.write_text(PAGE.format(lang=project.target_lang, title=title, body="\n".join(body)), "utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
