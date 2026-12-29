---
name: book-translation
description: Translate a whole book or a long story from an EPUB into another language as literature, so that it reads as if it had been written in that language, and rebuild a clean, checked EPUB. Covers reading the book first, a glossary and character notes, a sample chapter for approval, scene-by-scene translation, a blind editor who never sees the original, assembly, verification that no paragraph was lost, layout repair and the cover. Use it whenever someone wants a novel, story collection, memoir or other book translated, asks for a literary or artistic translation, wants an EPUB in another language, says an earlier machine translation sounds wooden, or wants to continue such a project, even if they never say "literary" or "EPUB". Not for user interface strings, documents of a page or two, or quick gists.
license: MIT
compatibility: Needs Python 3.9 or later (standard library only) and file access. Subagents are recommended for the editing pass. calibre or epubcheck is optional.
---

# Literary book translation

The goal is a book people enjoy reading, not a text that matches the original sentence by sentence.
You translate. The scripts only cut the book up, put it together and prove that nothing was lost; no
script and no other translation service writes any of the text.

What makes the difference, in order of effect:

1. The whole book is read before the first sentence is translated.
2. The user approves one real chapter and the disputed names before the rest is done.
3. Work goes by whole scenes, with the notes and the end of the previous chapter freshly read.
4. An editor who cannot see the original reads every chapter as a demanding reader.

Skipping one of these to save time is what produces the wooden translations people complain about.

## Before you start

- Agree on the target language, and ask about anything the user already cares about: names, how
  strong language should be handled, a series they have read in translation. Keep it to one short round.
- Never change the original file. Everything goes into a working folder and a new EPUB.
- The scripts are in `${CLAUDE_SKILL_DIR}/scripts` (the `scripts` folder next to this file). They are
  written below as `extract.py` and so on; run them with `python3`.
- Read `references/style.md` before translating. If the target language is Ukrainian, also read
  `references/ukrainian.md`. For another language, write the same kind of page into the notes
  first: dialogue punctuation, quotation marks, forms of address, typical calques from the source language.
- The user should have the right to translate the book, for example for their own reading. Protected
  (DRM) files are refused by the scripts; do not look for a way around that.

## 1. Extract and read the whole book

```
extract.py BOOK.epub WORK --to uk
```

This creates `WORK/source/NN-name.txt`, one line per paragraph: `file:n|tag| text`. An empty tag is
ordinary body text. The ids tie every translated line to its place in the book. The formats are
described in `references/formats.md`. If a chapter file is huge, extract again with `--depth 2`.

Read all of it, in order. Endings change how beginnings must be translated: who the narrator is, which
line returns as an echo, which pronoun would give away a secret. While reading, write `WORK/notes.md`
from `assets/notes-template.md`: narrative voice and the author's rhythm (terse, flowing, mixed), characters (gender, manner of speech, who addresses whom formally
or informally), a glossary of names and terms, recurring images and jokes with the ids where they occur.
Mark undecided renderings with `?`. For a long book, write notes after each chapter, because the reading
will not all stay in your context.

Look at the pictures too. Text inside them is not extracted.

## 2. Translate the first chapter, then stop

Translate it fully, including the editor pass (step 4), so that the user judges the real quality. Then show:

- the chapter as a page: `render.py WORK 02` writes `WORK/preview/02-….html`;
- the disputed decisions, briefly: the original, your choice, one or two alternatives, the reason. Title,
  main invented terms, names that mean something, formal or informal address between main characters;
- how you mean to treat difficult scenes (violence, sex, slurs), if the book has them.

Before you show it, read two or three pages of the narration in one go, the original first and then the translation, and listen to the rhythm.
Copied full stops are the fault that hides best: every sentence is fine, and the page sounds chopped. `rhythm.py WORK 02` shows how
sentences were joined and divided. Correct it now, and write what you learned under "Voice of the book" in the notes;
found after the whole book is done, it means going through every chapter again. See "Rhythm belongs to the paragraph" in `references/style.md`.

Wait for an answer. Changing a key term after one chapter is cheap, after fifteen it is not. When the user
corrects something, work out the principle behind it, write it into the notes and correct what is finished.

## 3. Translate chapter by chapter

For every chapter:

1. Reread `notes.md` and the last page or two of the previous translated chapter.
2. Read the whole source chapter again before writing.
3. Write the translation in large, whole scenes, not in batches of a fixed number of lines. Save each part to
   `WORK/draft/NN-part.txt` in the compact format:

   ```
   @7
   12 Text of paragraph 7:12.
   13 Text of 7:13 with <em>markup</em> kept.
   ```

   `@7` is the document number from the ids, not the number of the chapter file; a chapter may need several.

   `¶` inside a line starts a new paragraph, needed where the target language puts speech on its own line.
4. `merge.py WORK NN` joins the parts with the ids and refuses if any paragraph is missing or repeated.
   Run it once per chapter; later corrections go through `apply_notes.py`, so that merging again cannot wipe out edits.
5. `check.py WORK NN`. Fix the errors. Look at every notice: most are legitimate differences, but this is
   where a lost question or a sentence left in the source language shows up.
6. `rhythm.py WORK NN` compares the number and length of sentences with the source, narration apart from paragraphs with speech.
   'reread' means that nearly every full stop stayed where it was: read the paragraphs it lists, and a page around
   them, by ear. It is a prompt, not an error. A terse book may rightly stay so, and there is no figure to reach; joining sentences to
   improve one does harm. Without a chapter number it shows the whole book, where a fault common to all chapters is easiest to see.
7. Add new decisions to `notes.md`, with ids where a wording must be repeated exactly.

Translate chapters in order and by the same mind. Handing chapters to parallel translators gives every
character several voices and every term several names.

Chapter `00` holds the metadata, menu labels and page titles. Translate it last, when the titles are settled.

## 4. The blind editor

An editor who sees the original forgives the translation everything the original explains. One who
does not see it stumbles where a reader would. So:

1. `render.py WORK NN --editor` writes `WORK/editor/NN.txt`: only the translation, with ids.
2. Write the brief once from `assets/editor-brief.md`, in the target language, to `WORK/editor/BRIEF.md`.
3. Start a fresh subagent for each chapter. Give it the brief, the path of that one file, where to write its
   notes, and two or three sentences about who speaks how in this chapter. Do not give it the original, a summary of the plot
   or your doubts, and tell it not to open other files.
4. It returns lines `id|exact old text|suggested text|reason`.
5. Judge every note against the original yourself. Accept it, reject it, or write a third version: the editor
   is usually right that something is wrong, and less often right about how to mend it. A suggestion may read
   better and say something else. Reject notes that smooth out the author's deliberate strangeness, and leave
   alone what already sounds good.
   A remark on rhythm is for you to weigh too: the author may have wanted the short sentences. If the editor describes a longer
   chopped passage, go through all of it, not only the examples quoted.
6. Write what you did not accept as is into a decisions file and apply:
   `apply_notes.py WORK NN WORK/editor/NN.notes.txt WORK/editor/NN.decisions.txt`. Then run
   `check.py` again, and `render.py` if the user reads the previews.
7. If the same fault keeps coming back, add it to the notes so that the next chapter avoids it.

Without subagents, do the same as a separate pass: open only the editor copy, read it from start to end as a
reader who paid for the book, write the notes, and only then compare with the original.

Metadata, menu labels, footnotes and copyright pages need no editor. You can start on the next chapter while the
editor reads the previous one.

## 5. Assemble

```
build.py WORK OUT.epub
```

It copies the book with only the text, language, identifier and unusable fonts changed. Embedded fonts in
converted books are usually subsets without the letters of the target language; those are removed so
that the reader's own font is used. `build.py WORK OUT.epub --partial` makes a readable book from the chapters done so far.

A line that belongs to the paper edition only, such as a row of printing numbers, may be left out by making its whole
translation `[[drop]]`. The scripts then list it as dropped, so it stays a visible decision. Never use it for the author's text.

## 6. Verify

```
verify.py WORK OUT.epub
```

This reads both books again with a different parser and compares the visible text, the number of elements,
links, menu, manifest and packaging. It must end with `OK`. Read the notices too; they include problems inherited from the original. If calibre or epubcheck is
installed, its checker runs as well; if neither is, say so in your report.

Then open the book in a reader or browser and look at the title page, the contents, the start of a chapter, a scene
break and a picture. A correct file can still look wrong.

## 7. Repair the layout, and the cover if wanted

Run `layout.py OUT.epub` for a report. Converted books often break pages in the middle of a scene, have contents
without links, and carry leftovers of the paper edition. Read `references/layout-and-cover.md`, tell the
user what you found and what you suggest, and make the changes they want. Run `verify.py` on the result.

For the cover, translate its texts and either make the change with the tools you have or write a prompt for an image
model from `assets/cover-prompt.md`. `build.py --cover FILE` puts the finished picture in.

## Long projects and interruptions

A book does not fit into one context window. Keep the state on disk, not in memory: `notes.md` for decisions,
`draft/`, `target/` and `editor/` for work, `check.py WORK` for an overview of which chapters are translated
and edited. When you resume, run it, reread the notes and the end of the last finished chapter, and
continue from there. Before a long stretch, tell the user how much is left in chapters or words.

## Report honestly

At the end tell the user, briefly:

- where the new file is, and what was checked and what was not;
- every deliberate departure: puns replaced, names changed, slips of the author corrected, lines dropped;
- any passage you softened or would not translate, with its place. Never do this silently: a reader who trusts
  the translation has no way of noticing the gap.
