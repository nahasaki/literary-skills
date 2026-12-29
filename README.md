# Literary skills for Claude

| Skill | What it does |
|---|---|
| [book-translation](skills/book-translation/SKILL.md) | Translates a whole book as literature and rebuilds a clean, checked EPUB |

## book-translation

Machine translations of novels usually fail in the same way: each sentence is correct, and the book is unreadable.
This skill makes Claude work the way a careful translator and a publishing house do:

1. It reads the whole book first and writes notes: voice, rhythm, characters, who is on formal terms with whom, glossary, recurring images.
2. It translates one chapter and stops, so that you can judge the prose and settle the disputed names.
3. It translates the rest in order, by whole scenes, rereading the notes before each chapter, and listens to
   the rhythm of whole paragraphs, so that copied full stops do not chop up the prose.
4. Every chapter goes to an editor, a separate agent that **never sees the original** and lists the places where a reader would
   stumble. The translator checks each remark against the original.
5. Scripts put the book together and prove that no paragraph was lost. They never write any of the text.
6. If you like, it repairs the layout damage typical of converted EPUBs and prepares a translated cover.

It works for any pair of languages Claude knows well. Extra advice for Ukrainian is included; pages for other languages are welcome.

### Install

**Claude Code, as a plugin** (easy to update):

```
/plugin marketplace add nahasaki/literary-skills
/plugin install book-translation@literary-skills
```

**Claude Code, by hand:** copy the folder `skills/book-translation` to `~/.claude/skills/` for all your projects, or to
`.claude/skills/` inside one project.

**Claude apps:** make an archive whose top level is the skill folder, and upload it under Customize → Skills. The editing pass is better
in Claude Code, where a separate agent can do it.

```
cd skills && zip -r ../book-translation.zip book-translation
```

### Use

Put the EPUB in a folder, start Claude there and ask in your own words:

> Translate `my-book.epub` into Ukrainian. I want a literary translation that is a pleasure to read.

Claude shows you the first chapter before going on. This is the moment to be picky: names, tone, how strong the language may be.
A novel takes many hours and a lot of usage. The work is saved in a folder, so you can stop and later say "continue the translation".

### Requirements and limits

- Python 3.9 or later. Nothing else to install. If [calibre](https://calibre-ebook.com) or
  [epubcheck](https://www.w3.org/publishing/epubcheck/) is present, its checker is used as well.
- EPUB 2 and 3 with normal, reflowable text. Not for DRM-protected files, scans or fixed-layout books. Other formats have to be converted to
  EPUB first. Details: [formats.md](skills/book-translation/references/formats.md#supported-books).
- Quality depends on the model and on your answers after the first chapter.
- Translate only what you have the right to translate. A translation of a book under copyright is for your own reading, unless the
  rights holder agrees to more.

### Tests

```
python3 -m unittest discover -s tests
```

The tests build two small EPUBs from text written for this repository, translate them with prepared lines and check the result, including a
split paragraph and paragraphs lost on purpose at every stage.

## Adding another skill

Put it in `skills/<name>/SKILL.md`, add a plugin entry to `.claude-plugin/marketplace.json` and a row to the table above. Check with
`claude plugin validate .`.

## License

[MIT](LICENSE)
