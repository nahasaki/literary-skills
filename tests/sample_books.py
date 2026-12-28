"""Two small EPUBs with original text written for these tests, and their Ukrainian translation.

converted_book(): EPUB 2 the way converters leave it: a story cut into files by size, inline wrappers
around blocks, an unlinked contents page, a printer's key, a font with Latin letters only.
clean_book(): EPUB 3 with a separate navigation document, a footnote, entities, verse and a table.
"""
import struct
import zipfile
import zlib

CONTAINER = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
             '<rootfiles><rootfile full-path="OPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')


def png():
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0" + b"\x80" * 16 + b"".join(b"\0" + b"\x80" * 16 for _ in range(15)))) + chunk(b"IEND", b""))


PNG = png()


def latin_font():
    """The smallest file with a readable character map: basic Latin only."""
    sub = struct.pack(">HHHHHHH", 4, 32, 0, 4, 4, 1, 0) + struct.pack(">HHHHHHHHH", 0x7E, 0xFFFF, 0, 0x20, 0xFFFF, 0, 1, 0, 0)
    cmap = struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub
    return b"\0\1\0\0" + struct.pack(">HHHH", 1, 16, 0, 0) + b"cmap" + struct.pack(">III", 0, 28, len(cmap)) + cmap


def write(path, files):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER)
        for name, data in files.items():
            z.writestr("OPS/" + name, data, zipfile.ZIP_DEFLATED)


def page(body, title="", extra=""):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml"{extra}>\n<head>\n<title>{title}</title>\n'
            f'<link rel="stylesheet" href="style.css" type="text/css"/>\n</head>\n<body class="z">\n{body}\n</body>\n</html>\n')


def converted_book(path):
    p = lambda *lines: "\n".join(f'<p class="p1">{x}</p>' for x in lines)
    title = lambda i, t: f'<span id="{i}"><div class="title1">\n<p class="p">{t}</p>\n</div>'
    pages = {
        "ch-0.xhtml": page('<div class="image"><img src="cover.png" alt=""/></div>\n' + p("Contents", "The Lamp", "The Ferry", "Copyright")),
        "ch-1.xhtml": page(title("s1", "THE LAMP") + p(
            "THE KEEPER climbed the stairs twice a night, and twice a night he counted them.",
            "“A hundred and four,” said Marta from below. “It was a hundred and four yesterday, too.”",
            "He went on climbing. The <em>Heron</em> was due before dawn, and the lamp had never once been late.") + "</span>"),
        "ch-2.xhtml": page(p("She waited until his steps stopped. Then she said, “One day you’ll count a hundred and five.”")
                           + '\n<p class="subtitle">* * *</p>\n' + p("In the morning there was a new stair at the top, wet with salt.")),
        "ch-3.xhtml": page(title("s2", "THE FERRY") + p(
            "Nobody paid on the way over. You paid on the way back, if there was one.", "“Hop in,” said the ferryman, who had no hops in him at all.") + "</span>"),
        "ch-4.xhtml": page(title("s3", "COPYRIGHT") + p("Written for the tests of this repository.", "1 3 5 7 9 10 8 6 4 2") + "</span>"),
    }
    ncx = "".join(f'<navPoint id="n{i}" playOrder="{i}"><navLabel><text>{t}</text></navLabel><content src="{s}"/></navPoint>'
                  for i, (t, s) in enumerate([("THE LAMP", "ch-1.xhtml#s1"), ("THE FERRY", "ch-3.xhtml#s2"), ("COPYRIGHT", "ch-4.xhtml#s3")], 1))
    ncx = ('<?xml version="1.0" encoding="UTF-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" xml:lang="en"><head>'
           '<meta name="dtb:uid" content="urn:uuid:sample-1"/></head><docTitle><text>Salt Stairs</text></docTitle><navMap>' + ncx + "</navMap></ncx>")
    items = "".join(f'<item id="c{i}" href="ch-{i}.xhtml" media-type="application/xhtml+xml"/>\n' for i in range(5))
    opf = ('<?xml version="1.0" encoding="UTF-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="bookid">\n'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf"><dc:title>Salt Stairs</dc:title>'
           '<dc:creator opf:role="aut" opf:file-as="Test, Ann">Ann Test</dc:creator><dc:language>en</dc:language>'
           '<dc:identifier id="bookid">urn:uuid:sample-1</dc:identifier><meta name="cover" content="img"/></metadata>\n<manifest>\n' + items +
           '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>\n<item id="css" href="style.css" media-type="text/css"/>\n'
           '<item id="img" href="cover.png" media-type="image/png"/>\n<item id="font" href="fonts/latin.ttf" media-type="application/x-font-ttf"/>\n'
           '</manifest>\n<spine toc="ncx">' + "".join(f'<itemref idref="c{i}"/>\n' for i in range(5)) + "</spine>\n</package>")
    css = "@font-face {\n\tfont-family: 'Sample';\n\tsrc: url(fonts/latin.ttf);\n}\n\n.z {\n\tfont-family: 'Sample', serif;\n}\n"
    write(path, {"content.opf": opf, "toc.ncx": ncx, "style.css": css, "cover.png": PNG, "fonts/latin.ttf": latin_font(), **pages})


# Drafts by chapter number, in the format merge.py reads.
CONVERTED = {
    "00": """@package
1 Солоні сходи
2 Анна Тест
3 Тест, Анна
4 ЛАМПА
5 ПОРОМ
6 АВТОРСЬКІ ПРАВА
""",
    "01": """@0
1 Зміст
2 Лампа
3 Пором
4 Авторські права
""",
    "02": """@1
1 ЛАМПА
2 ДОГЛЯДАЧ двічі за ніч піднімався сходами й двічі за ніч їх лічив.
3 — Сто чотири, — сказала знизу Марта. — І вчора було сто чотири.
4 Він піднімався далі. <em>«Чапля»</em> мала прийти ще вдосвіта, а лампа досі ні разу не спізнилася.
@2
1 Вона дочекалася, поки стихнуть кроки.¶— Колись налічиш сто п’ять, — сказала тоді.
3 Уранці нагорі була нова сходинка, мокра від солі.
""",
    "03": """@3
1 ПОРОМ
2 Туди ніхто не платив. Платили назад, якщо було яке назад.
3 — Стрибай, — сказав поромник, який зроду не стрибав.
""",
    "04": """@4
1 АВТОРСЬКІ ПРАВА
2 Написано для тестів цього репозиторію.
3 [[drop]]
""",
}


def clean_book(path):
    html = lambda body, title: page(body, title, ' xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en-GB" lang="en-GB"')
    one = html('<section epub:type="chapter"><h1 id="start">The <i>Quiet</i>&nbsp;Bell</h1>\n'
               '<p class="first"><span class="calibre3">The bell rang at noon,\n   which was wrong.<a epub:type="noteref" href="notes.xhtml#n1" id="r1">1</a></span></p>\n'
               '<p><span class="calibre3">“Who died?” Oskar asked. The baker shrugged &amp; went on kneading.</span></p>\n'
               '<div>Loose text in a box<p>and a paragraph after it</p>then more loose text.</div>\n'
               '<pre>One for the river,\nTwo for the rain.</pre>\n'
               '<table><tr><td>Noon</td><td>12</td></tr></table>\n'
               '<p><img src="map.png" alt="A map of the village"/></p>\n<p>&nbsp;</p>\n<p lang="fr">Bonne nuit, mes amis.</p></section>', "The Quiet Bell")
    notes = html('<h2>Notes</h2><aside epub:type="footnote" id="n1"><p><a href="ch1.xhtml#r1">1</a> Noon belonged to the other bell.</p></aside>', "The Quiet Bell")
    nav = html('<nav epub:type="toc"><h1>Contents</h1><ol><li><a href="ch1.xhtml#start">The Quiet Bell</a></li><li><a href="notes.xhtml">Notes</a></li></ol></nav>', "The Quiet Bell")
    opf = ('<?xml version="1.0" encoding="UTF-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">\n'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>The Quiet Bell</dc:title><dc:creator id="a">Ann Test</dc:creator>'
           '<meta refines="#a" property="file-as">Test, Ann</meta><dc:language>en-GB</dc:language><dc:identifier id="id">sample-2</dc:identifier>'
           '<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata>\n<manifest>\n'
           '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>\n<item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>\n'
           '<item id="c2" href="notes.xhtml" media-type="application/xhtml+xml"/>\n<item id="map" href="map.png" media-type="image/png"/>\n'
           '<item id="css" href="style.css" media-type="text/css"/>\n</manifest>\n<spine><itemref idref="c1"/><itemref idref="c2"/></spine>\n</package>')
    write(path, {"content.opf": opf, "nav.xhtml": nav, "ch1.xhtml": one, "notes.xhtml": notes, "map.png": PNG, "style.css": "p { margin: 0 }\n"})


CLEAN = {
    "00": "@package\n1 Тихий дзвін\n2 Анна Тест\n3 Тест, Анна\n",
    "01": """@0
1 <i>Тихий</i> дзвін
2 Дзвін ударив опівдні, і це було не до ладу.<a epub:type="noteref" href="notes.xhtml#n1" id="r1">1</a>
3 — Хто помер? — спитав Оскар.¶Пекар стенув плечима й місив собі далі.
4 Текст просто в коробці
5 і абзац після нього
6 а далі знову текст без абзацу.
7 Раз — для річки,&#10;Два — для дощу.
8 Полудень
10 <img src="map.png" alt="Мапа села"/>
11 Bonne nuit, mes amis.
""",
    "02": """@1
1 Примітки
2 <a href="ch1.xhtml#r1">1</a> Полудень належав іншому дзвонові.
""",
    "03": """@2
1 Зміст
2 Тихий дзвін
3 Примітки
""",
}
