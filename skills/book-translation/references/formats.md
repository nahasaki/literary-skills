# Working folder, formats and scripts

```
WORK/
  project.json     book path, languages, letters that must not occur in the target text
  notes.md         voice, characters, glossary, echoes, decisions
  source/NN-*.txt  extracted text, never edited
  draft/NN*.txt    your translation in the compact format
  target/NN-*.txt  merged translation, the text that goes into the book
  editor/          copies for the blind editor, its notes, your decisions
  preview/         HTML pages for the user
```

Every script prints its own help with `-h`. `WORK` is the folder above, `NN` the number of a chapter file.

## Aligned lines (`source/`, `target/`)

```
5:12|| The rain had <em>stopped</em>.
5:13|p.break| * * *
5:14|h2.chapter/span| Four
```

`file:n|tag| inner html`. `file` is the document's position in the reading order, `n` the unit in it. The tag shows
the element and its class, an empty tag stands for ordinary body text, `~` in front means loose text that shares its element
with other blocks. `.@fr` marks a passage that the book itself declares to be in another language (here French): it normally stays as it
is. Ids and tags are never changed. In `00-package.txt` the ids are `package:n`.

The number in front of the colon is the document's, not the chapter file's: `03-….txt` may hold ids 4:1 to 6:80.

Inside the text:

- keep links, anchors, images and footnote marks (`<a …>`, `id=…`, `<img …>`) exactly as they are, in the right place of the new sentence. Only
  `alt` and `title` are translated. `check.py` treats a lost one as an error;
- `<em>`, `<strong>` and similar may move or change in number if the emphasis works differently. `check.py` mentions it;
- write `&amp;` and `&lt;` for the characters & and <;
- `&#10;` is a line break inside preformatted verse;
- `¶` splits the paragraph in two. Only in paragraphs, not in headings or table cells, and not between `<em>` and `</em>` in the
  line: close the markup before it and open it again after. Wrappers shown in the tag (`p/span`) are repeated for you. So
  is the class: a chapter's first paragraph with a drop cap or without an indent gives two such paragraphs, so avoid splitting it;
- `[[drop]]` as the whole text leaves the block out of the book.

## Draft

```
@5
12 Дощ <em>ущух</em>.
14 Чотири
```

`@file` when the number before the colon changes, then `n text`. Units without letters (`* * *`, ornaments, bare numbers) are
copied automatically and may be omitted. A picture on its own line is listed only if it has an alternative text: write the `<img>` tag with `alt` translated. A chapter may be spread over several files: `draft/03-a.txt`, `draft/03-b.txt`. For chapter 00 write `@package`.

## Editor notes and decisions

Notes: `id|exact old text|suggested text|reason`, one per line. The old text must occur exactly once in its unit.

Decisions, only for notes not taken as they are:

```
-5:12|Дощ
5:14|old text quoted in the note|your own wording
# a comment
```

An empty decisions file means that you checked every note and accepted them all. If anything cannot be applied,
nothing is written, and the script says why. Every successful run keeps the previous version as `.before-edit-N`.

The same script makes any other correction, for example a term changed throughout the book: a file with lines
`id|old|new`, without a decisions file.

## Scripts

| Script | Purpose |
|---|---|
| `extract.py BOOK WORK --to LANG [--from LANG] [--depth N]` | cut the book into chapter files |
| `merge.py WORK NN` | draft + ids = `target/`, refuses if a paragraph is missing |
| `check.py WORK [NN]` | compare a chapter with the source; without `NN`, an overview of the project |
| `rhythm.py WORK [NN]` | compare the number and length of sentences; before translation, show those of the source |
| `render.py WORK NN [--editor]` | reading page, or the editor's copy |
| `apply_notes.py WORK NN NOTES [DECISIONS]` | apply editor notes or corrections |
| `build.py WORK OUT [--fonts auto/keep/drop] [--cover IMAGE] [--partial]` | make the translated EPUB |
| `verify.py WORK OUT` | independent check against the original |
| `layout.py BOOK [OUT --join A-B,… --link-contents N]` | report and repair layout damage |

`forbidden_letters` in `project.json` is filled in for a few languages. Add letters that would betray a
wrong keyboard or a wrong language in yours.

## Supported books

- EPUB 2 and EPUB 3 with reflowable, well-formed XHTML in UTF-8 or UTF-16, whatever the class names, with NCX or navigation document or both.
- Paragraphs may be `<p>`, `<div>`, list items, table cells, headings, verse in `<pre>`; wrappers and loose text are handled.

Not supported, or only partly:

- DRM-protected files are refused.
- Scans and fixed-layout books: text in images, and text inside SVG drawings or MathML, is not extracted.
- Books that separate paragraphs with `<br/>` inside one element come out as one enormous unit (`extract.py` warns). Convert EPUB to EPUB with calibre and suitable heuristics first.
- Broken XHTML is refused with the place of the error. A calibre EPUB-to-EPUB conversion usually repairs it.
- Right-to-left target languages: the text goes through, but page direction has to be set by hand.
- Audio overlays and JavaScript are copied without change; text they contain is not translated.
- Other formats (FB2, MOBI, AZW3, DOCX): convert to EPUB with calibre first.
