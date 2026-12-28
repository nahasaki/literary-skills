# Layout repair and the cover

Many EPUBs were converted from another format or scanned from paper. The translation is a good moment to
repair them, but it is a separate decision: show the user what is wrong and let them choose. Do it on the built file and
keep the version before, so that `verify.py` can confirm that the text did not change.

## What to look for

`layout.py BOOK.epub` lists the documents and reports most of these.

1. **Fonts without the target alphabet.** Words show empty boxes, or single letters in another typeface. `build.py` removes such
   fonts. If the design depends on a font, replace it with a free one that covers the language.
2. **Stories cut into files by size.** Every file starts on a new page, so the page breaks in the middle of a scene. The report
   shows the words on both sides of each cut. Join only real continuations: a dedication, an epigraph
   or a copyright page must stay alone. `layout.py IN.epub OUT.epub --join 4-6,8-9`
3. **Files that are too large.** Old devices are slow with documents over about 300 KB. Join such a story in two parts that
   meet at a scene break.
4. **Contents without links.** A bare list of titles copied from paper. `--link-contents N` links every line that equals a menu entry. Entries
   worded differently have to be linked by hand.
5. **Leftovers of the paper edition.** Page numbers in the contents, printing numbers (1 3 5 7…), "printed and bound in…", running heads in the
   middle of the text. Use `[[drop]]` in `target/` for these, tell the user, and keep rights notices.
6. **Pictures with text**, such as a title page saved as an image. Replace it with real text in the target language.
7. **Titles and scene breaks marked in different ways.** Three asterisks here, four there, a chapter title set as a paragraph.
8. **Page titles and menu.** Every chapter in the menu, sensible names, no "Unknown" or file names.

For design changes beyond joins and links (title page, contents page, spacing), unpack a copy of the built EPUB, edit the
XHTML and CSS, and pack it again with `mimetype` first and uncompressed:

```
zip -X0 ../out.epub mimetype && zip -Xr9D ../out.epub . -x mimetype
```

Keep the existing style of the book: centre what it centres, reuse its classes, avoid fixed colours, because
readers have dark themes. Then run `verify.py` and look at the pages. A contents page rebuilt by hand changes text on
purpose, so expect `verify.py` to point exactly there and nowhere else.

## The cover

1. List every text on the cover, with its place and look: title, subtitle, author, quotation, award, publisher.
2. Translate it as cover copy. The title and the author's name must match the metadata. Check that the styling obeys the target language:
   a name set in small letters may be a design choice in English and look like a mistake elsewhere.
3. Leave trademarks and publishers' logos alone.
4. Fill in `assets/cover-prompt.md` for an image model. The prompt must say what may not change just as clearly as what does.
5. Compare the result with the original letter by letter. Image models misspell, above all in alphabets
   other than Latin, and quietly repaint details.
6. `build.py WORK OUT.epub --cover cover.jpg`. Keep the proportions of the original picture. If the cover page states its size (`viewBox`, `width`,
   `height`), change it there too.

A translated cover imitates a real edition. It is fine on the user's own shelf; it should not be passed off as the publisher's.
