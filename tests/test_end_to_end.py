"""End-to-end tests: python3 -m unittest discover -s tests -v"""
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import tracemalloc
import unittest
import warnings
import xml.etree.ElementTree as ET
import zipfile

import sample_books

SCRIPTS = pathlib.Path(__file__).resolve().parents[1] / "skills" / "book-translation" / "scripts"


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = pathlib.Path(folder.name)
        self.book, self.work, self.out = self.dir / "book.epub", self.dir / "work", self.dir / "book.uk.epub"

    def run_script(self, name, *args, ok=True):
        r = subprocess.run([sys.executable, "-B", str(SCRIPTS / name), *map(str, args)], capture_output=True, text=True, encoding="utf-8")
        text = r.stdout + r.stderr
        self.assertEqual(r.returncode == 0, ok, text)
        self.assertNotIn("Traceback", text)
        return text

    def translate(self, make, drafts):
        make(self.book)
        self.run_script("extract.py", self.book, self.work, "--to", "uk")
        for number, text in drafts.items():
            (self.work / "draft" / f"{number}.txt").write_text(text, "utf-8")
            self.run_script("merge.py", self.work, number)

    def target(self, number):
        return next((self.work / "target").glob(f"{number}-*.txt"))

    def edit(self, number, old, new):
        path = self.target(number)
        text = path.read_text("utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), "utf-8")

    def build(self, *args):
        text = self.run_script("build.py", self.work, self.out, *args)
        self.zip = zipfile.ZipFile(self.out)
        self.addCleanup(self.zip.close)
        return text

    def read(self, name):
        return self.zip.read("OPS/" + name).decode("utf-8")


class ConvertedBook(Case):
    def setUp(self):
        super().setUp()
        self.translate(sample_books.converted_book, sample_books.CONVERTED)

    def test_whole_process(self):
        original = self.book.read_bytes()
        self.run_script("check.py", self.work)
        self.assertIn("latin.ttf: no glyphs", self.build())
        self.assertIn("OK", self.run_script("verify.py", self.work, self.out, "--no-external"))
        self.assertEqual(original, self.book.read_bytes())
        page = self.read("ch-2.xhtml")
        self.assertIn('<p class="p1">Вона дочекалася, поки стихнуть кроки.</p>\n<p class="p1">— Колись налічиш', page)
        self.assertIn("<dc:language>uk</dc:language>", self.read("content.opf"))
        self.assertIn('opf:file-as="Тест, Анна"', self.read("content.opf"))
        self.assertNotIn("sample-1", self.read("content.opf") + self.read("toc.ncx"))
        self.assertNotIn("7 9 10 8", self.read("ch-4.xhtml"))
        self.assertNotIn("@font-face", self.read("style.css"))
        self.assertNotIn("OPS/fonts/latin.ttf", self.zip.namelist())

    def test_story_stays_in_one_chapter_file(self):
        self.assertRegex(self.target("02").read_text("utf-8"), r"(?s)^1:1\|.*\n2:3\|")

    def test_layout_repair(self):
        self.build()
        report = self.run_script("layout.py", self.out)
        self.assertIn("--join 1-2", report)
        self.assertIn("--link-contents 0", report)
        better = self.dir / "better.epub"
        self.run_script("layout.py", self.out, better, "--join", "1-2", "--link-contents", 0)
        self.assertIn("OK", self.run_script("verify.py", self.work, better, "--no-external"))
        with zipfile.ZipFile(better) as z:
            self.assertNotIn("OPS/ch-2.xhtml", z.namelist())
            self.assertIn('href="ch-1.xhtml#s1"', z.read("OPS/ch-0.xhtml").decode())

    def test_lost_paragraph_is_caught(self):
        """Lost in the draft, in the translated file, and in the finished book."""
        draft = self.work / "draft" / "03.txt"
        draft.write_text(re.sub(r"(?m)^2 .*\n", "", draft.read_text("utf-8")), "utf-8")
        self.assertIn("missing: 3:2", self.run_script("merge.py", self.work, "03", "--force", ok=False))
        self.build()
        broken = self.dir / "broken.epub"
        with zipfile.ZipFile(broken, "w") as z:
            for i in self.zip.infolist():
                data = self.zip.read(i)
                if i.filename.endswith("ch-3.xhtml"):
                    data = re.sub(r'<p class="p1">Туди.*?</p>\n', "", data.decode()).encode()
                z.writestr(i, data)
        report = self.run_script("verify.py", self.work, broken, "--no-external", ok=False)
        self.assertIn("text of the new book differs", report)
        self.assertIn("<p> elements: expected", report)
        path = self.target("03")
        path.write_text(re.sub(r"(?m)^3:2\|.*\n", "", path.read_text("utf-8")), "utf-8")
        self.assertIn("missing units: 3:2", self.run_script("check.py", self.work, "03", ok=False))
        self.run_script("build.py", self.work, self.out, ok=False)

    def test_paragraph_missing_from_source_is_caught(self):
        self.build()
        for folder in ("source", "target"):
            path = next((self.work / folder).glob("03-*.txt"))
            path.write_text(re.sub(r"(?m)^3:2\|.*\n", "", path.read_text("utf-8")), "utf-8")
        self.assertIn("missing from source/", self.run_script("verify.py", self.work, self.out, "--no-external", ok=False))

    def test_merge_keeps_edited_file(self):
        self.assertIn("exists", self.run_script("merge.py", self.work, "03", ok=False))

    def test_editor_notes(self):
        notes, decisions = self.dir / "notes.txt", self.dir / "decisions.txt"
        notes.write_text("3:2|Туди ніхто не платив|Туди везли задарма|ритм\n3:3|Стрибай|Сідай|гра слів\n1:1|x|y|\n", "utf-8")
        self.assertIn("decisions file", self.run_script("apply_notes.py", self.work, "03", notes, ok=False))
        decisions.write_text("-3:3|Стрибай\n", "utf-8")
        self.assertIn("nothing written", self.run_script("apply_notes.py", self.work, "03", notes, decisions, ok=False))
        self.assertIn("Туди ніхто не платив", self.target("03").read_text("utf-8"))
        decisions.write_text("# checked\n-3:3|Стрибай\n-1:1\n", "utf-8")
        self.run_script("apply_notes.py", self.work, "03", notes, decisions)
        text = self.target("03").read_text("utf-8")
        self.assertIn("Туди везли задарма", text)
        self.assertIn("— Стрибай", text)
        self.assertIn("corrections applied: 1", self.run_script("check.py", self.work))

    def test_editor_copy_has_no_source_text(self):
        self.run_script("render.py", self.work, "02", "--editor")
        text = (self.work / "editor" / "02.txt").read_text("utf-8")
        self.assertIn("[1:2] ДОГЛЯДАЧ", text)
        self.assertNotIn("KEEPER", text)
        self.run_script("render.py", self.work, "02")

    def test_mistakes_are_reported(self):
        self.edit("02", "</em>", "")
        self.edit("02", "Колись", "Колысь")
        report = self.run_script("check.py", self.work, "02", ok=False)
        self.assertIn("<em> is not closed", report)
        self.assertIn("letters foreign to 'uk': ы", report)

    def test_untranslated_text_is_noticed(self):
        self.edit("02", "Уранці нагорі була", "In the morning there was")
        self.assertIn("source words left: in the morning there", self.run_script("check.py", self.work, "02"))

    def test_partial_build(self):
        self.target("03").unlink()
        self.run_script("build.py", self.work, self.out, ok=False)
        self.assertIn("PARTIAL", self.build("--partial"))
        self.assertIn("ДОГЛЯДАЧ", self.read("ch-1.xhtml"))
        self.assertIn("Nobody paid", self.read("ch-3.xhtml"))

    def test_original_is_never_overwritten(self):
        self.run_script("build.py", self.work, self.book, ok=False)


class UntrustedBook(unittest.TestCase):
    """A book may come from anywhere."""

    def setUp(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        sys.dont_write_bytecode = True

    def test_preview_drops_active_markup(self):
        from render import clean
        text = clean('A <em onclick="x()">word</em> <a href="javascript:x()">link</a><script>bad()</script><svg onload="x()"><text>bad</text></svg>'
                     '<img src="x" onerror="x()" alt="&lt;b&gt;map"/><iframe src="x">bad</iframe> &lt;script&gt; &amp; end')
        self.assertEqual(text, "A <em>word</em> link[&lt;b&gt;map] &lt;script&gt; &amp; end")

    def open_book(self, path):
        import epublib
        return epublib.Book(path)

    def test_oversized_and_odd_archives_are_refused(self):
        import epublib
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "book.epub"
            sample_books.clean_book(path)
            limit, epublib.MAX_MEMBER = epublib.MAX_MEMBER, 100
            try:
                with self.assertRaisesRegex(SystemExit, "unreasonable size"):
                    self.open_book(path)
            finally:
                epublib.MAX_MEMBER = limit
            with zipfile.ZipFile(path, "a") as z:
                z.writestr("OPS/x.ttf", b"x", zipfile.ZIP_BZIP2)
            with self.assertRaisesRegex(SystemExit, "compression method"):
                self.open_book(path)

    def test_repeated_file_names_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "book.epub"
            sample_books.clean_book(path)
            with zipfile.ZipFile(path, "a") as z, warnings.catch_warnings():
                warnings.simplefilter("ignore")
                z.writestr("OPS/x.ttf", b"x")
                z.writestr("OPS/x.ttf", b"xx")
            with self.assertRaisesRegex(SystemExit, "same name"):
                self.open_book(path)

    def test_understated_size_does_not_unpack_a_bomb(self):
        """The header says 10 bytes, the data unpacks to 200 MB."""
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "book.epub"
            sample_books.clean_book(path)
            with zipfile.ZipFile(path, "a") as z:
                z.writestr("OPS/bomb.ttf", bytes(200_000_000), zipfile.ZIP_DEFLATED)
            data = path.read_bytes()
            at = data.rfind(b"PK\1\2", 0, data.rfind(b"OPS/bomb.ttf"))
            path.write_bytes(data[:at + 24] + struct.pack("<I", 10) + data[at + 28:])
            book = self.open_book(path)
            self.addCleanup(book.zip.close)
            tracemalloc.start()
            try:
                with self.assertRaisesRegex(SystemExit, "damaged"):
                    book.read("OPS/bomb.ttf")
                self.assertLess(tracemalloc.get_traced_memory()[1], 20_000_000)
            finally:
                tracemalloc.stop()

    def test_hostile_font_is_cheap(self):
        from build import font_ranges
        def font(sub):
            cmap = struct.pack(">HHHHI", 0, 1, 3, 10, 12) + sub
            return b"\0\1\0\0" + struct.pack(">HHHH", 1, 16, 0, 0) + b"cmap" + struct.pack(">III", 0, 28, len(cmap)) + cmap
        head = struct.pack(">HHIII", 12, 0, 0, 0, 1)
        self.assertEqual(font_ranges(font(head + struct.pack(">III", 0, 0xFFFFFFFF, 0))), [(0, 0xFFFFFFFF)])
        self.assertIsNone(font_ranges(font(struct.pack(">HHIII", 12, 0, 0, 0, 0xFFFFFFFF))))
        self.assertIsNone(font_ranges(b"\0\1\0\0"))
        # Many tables that overlap in the same bytes: the limit holds for all of them together.
        count, groups = 60, 30_000
        table = struct.pack(">HHIII", 12, 0, 0, 0, groups)
        records = b"".join(struct.pack(">HHI", 3, 10, 4 + 8 * count + 16 * i) for i in range(count))
        cmap = struct.pack(">HH", 0, count) + records + table * count + bytes(12 * groups)
        data = b"\0\1\0\0" + struct.pack(">HHHH", 1, 16, 0, 0) + b"cmap" + struct.pack(">III", 0, 28, len(cmap)) + cmap
        self.assertIsNone(font_ranges(data))


class Rhythm(Case):
    def rhythm(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        sys.dont_write_bytecode = True
        import rhythm
        return rhythm

    def test_division_into_sentences(self):
        sentences = self.rhythm().sentences
        for text, lengths in {
            "Mr. Hale met J. R. Dunn. They left.": [6, 2],
            "So did I. Then it stopped… and began again.": [3, 6],
            "He came. <em>She</em> left. (Nobody saw.) “Fine.” End": [2, 2, 2, 1, 1],
            "“Who is it?” he asked.": [5],
            "At 3.5 metres it broke.": [4],
            "Це був я. Жив на вул. Садовій. Там тихо.": [3, 4, 2],
            "Стало тихо.¶— Ходімо. — Він устав.": [2, 1, 2],
            "他来了。她走了。": [1, 1],
        }.items():
            self.assertEqual(sentences(text), lengths, text)

    def test_kept_borders_are_noticed_and_joined_ones_are_not(self):
        rhythm = self.rhythm()
        source = [12, 9, 11, 8]
        kept = rhythm.summary([("1:1", False, source, [9, 4, 5, 5])] * 10)
        self.assertRegex(kept, r"40 -> +40 +1\.00 .* 0% -> 75% +100% +reread$")
        self.assertNotIn("reread", rhythm.summary([("1:1", False, source, [14, 13])] * 10))
        self.assertIn("few sentences", rhythm.summary([("1:1", False, source, source)]))

    def test_choppy_paragraphs_are_listed_worst_first(self):
        rows = [("1:1", False, [9, 9, 9, 9], [4, 4, 4, 9]), ("1:2", False, [3, 3, 3], [3, 3, 3]), ("1:3", False, [9, 9, 9, 9], [4, 4, 4, 4])]
        self.assertEqual([x.split(": ")[0] for x in self.rhythm().choppy(rows)], ["1:3", "1:1"])

    def test_report_is_never_an_error(self):
        self.translate(sample_books.converted_book, {})
        alone = self.run_script("rhythm.py", self.work)
        self.assertNotIn("->", alone.split("How to read")[0])           # nothing translated yet: the source alone
        (self.work / "draft" / "02.txt").write_text(sample_books.CONVERTED["02"], "utf-8")
        self.run_script("merge.py", self.work, "02")
        self.assertRegex(self.run_script("rhythm.py", self.work), r"02-\S+ +\d+ -> +\d+")
        report = self.run_script("rhythm.py", self.work, "02")
        self.assertRegex(report, r"narration +4 -> +\d+")               # headings and '* * *' are no sentences
        self.assertRegex(report, r"with speech +\d+ -> +\d+")
        self.assertIn("There is no figure to reach", report)


class CleanBook(Case):
    def test_whole_process(self):
        self.translate(sample_books.clean_book, sample_books.CLEAN)
        self.run_script("check.py", self.work)
        self.build()
        self.assertIn("OK", self.run_script("verify.py", self.work, self.out, "--no-external"))
        page = self.read("ch1.xhtml")
        self.assertIn('<p><span class="calibre3">— Хто помер? — спитав Оскар.</span></p>\n<p><span class="calibre3">Пекар', page)
        self.assertIn('xml:lang="uk" lang="uk"', page)
        self.assertIn('<p lang="fr">Bonne nuit', page)
        self.assertIn('alt="Мапа села"', page)
        ET.fromstring(page.encode())            # no DOCTYPE, so named entities would stop a strict reader
        self.assertNotIn("identical", self.run_script("check.py", self.work, "01"))     # the French line is marked as French
        self.run_script("render.py", self.work, "01")
        preview = next((self.work / "preview").glob("01-*.html")).read_text("utf-8")
        self.assertIn("[Мапа села]", preview)
        self.assertIn("Раз — для річки,<br/>", preview)
        self.assertIn("Тихий дзвін</a>", self.read("nav.xhtml"))
        self.assertIn("<title>Тихий дзвін</title>", page)

    def test_named_entity_is_an_error(self):
        self.translate(sample_books.clean_book, sample_books.CLEAN)
        self.build()
        broken = self.dir / "broken.epub"
        with zipfile.ZipFile(broken, "w") as z:
            for i in self.zip.infolist():
                z.writestr(i, self.zip.read(i).replace(b"&#160;", b"&nbsp;"))
        self.assertIn("named entities", self.run_script("verify.py", self.work, broken, "--no-external", ok=False))

    def test_wrong_document_number_gets_a_hint(self):
        self.translate(sample_books.clean_book, {})
        (self.work / "draft" / "01.txt").write_text(sample_books.CLEAN["01"].replace("@0", "@1"), "utf-8")
        self.assertIn("need these headers in the draft: @0", self.run_script("merge.py", self.work, "01", ok=False))

    def test_lost_footnote_link_is_an_error(self):
        self.translate(sample_books.clean_book, sample_books.CLEAN)
        path = self.target("01")
        path.write_text(re.sub(r"<a epub.*?</a>", "", path.read_text("utf-8")), "utf-8")
        self.assertIn("link, anchor or image changed", self.run_script("check.py", self.work, "01", ok=False))

    def test_protected_book_is_refused(self):
        sample_books.clean_book(self.book)
        with zipfile.ZipFile(self.book, "a") as z:
            z.writestr("META-INF/encryption.xml", '<encryption xmlns:e="http://www.w3.org/2001/04/xmlenc#"><e:EncryptedData><e:EncryptionMethod Algorithm="aes"/>'
                       '<e:CipherData><e:CipherReference URI="OPS/ch1.xhtml"/></e:CipherData></e:EncryptedData></encryption>')
        self.assertIn("DRM-protected", self.run_script("extract.py", self.book, self.work, "--to", "uk", ok=False))


if __name__ == "__main__":
    unittest.main()
