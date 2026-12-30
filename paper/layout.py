"""Small, deterministic report layout with explicit width and page checks."""

from pathlib import Path

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from analysis.figures import BLUE, INK, LIGHT, SLATE, SOFT

FONT = Path(reportlab.__file__).parent / "fonts"
for face, name in (("Regular", "Vera"), ("Bold", "VeraBd"), ("Italic", "VeraIt")):
    pm.registerFont(TTFont(face, str(FONT / (name + ".ttf"))))

W, H = 612, 792
L, R = 46, 566
BODY = R - L


class Book:
    def __init__(self, path, draft=False):
        self.file = Canvas(str(path), pagesize=(W, H), invariant=1, pageCompression=1)
        self.file.setTitle("Parallax Q65 | A radio array in 8 KiB per telescope")
        self.file.setAuthor("Parallax-Q65 contributors")
        self.file.setSubject(
            "Earth-Venus-Earth radio, distributed reception and blind signal trials"
        )
        self.file.setCreator("Parallax-Q65 report builder")
        self.file.setKeywords("Q65-120B SigMF Venus CAMRAS distributed radios")
        self.file.showOutline()
        self.draft = draft
        self.i = 0
        self.y = 0.0
        self.width_checks = []
        self.pages = []

    def line(self, x, t, u, v, color=LIGHT, width=0.65):
        c = self.file
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(width)
        c.line(x, H - t, u, H - v)

    def box(self, x, y, w, h, fill):
        c = self.file
        c.setFillColor(HexColor(fill))
        c.rect(x, H - y - h, w, h, stroke=0, fill=1)

    def txt(self, x, y, s, size=10, face="Regular", color=INK, align="start", limit=None):
        c = self.file
        s = str(s)
        if not s:
            return
        width = pm.stringWidth(s, face, size)
        if limit is not None and width > limit + 0.5:
            self.width_checks.append((self.i, "width", round(width, 1), limit, s))
        if any(ord(ch) not in pm.getFont(face).face.charToGlyph for ch in s if ord(ch) > 126):
            bad = {
                ch
                for ch in s
                if ord(ch) > 126 and ord(ch) not in pm.getFont(face).face.charToGlyph
            }
            self.width_checks.append((self.i, "missing glyph", sorted(bad)))
        c.setFont(face, size)
        c.setFillColor(HexColor(color))
        draw = {"start": c.drawString, "middle": c.drawCentredString, "end": c.drawRightString}[
            align
        ]
        draw(x, H - y, s)

    def page(self, label, title=None):
        if self.i:
            self.finish_page()
        self.i += 1
        c = self.file
        key = f"p{self.i}"
        c.bookmarkPage(key)
        c.addOutlineEntry(title or "Summary", key, level=0)
        c.setStrokeColor(HexColor(INK))
        c.setLineWidth(1.12)
        c.arc(L, H - 35, L + 17, H - 18, 180, 180)
        c.arc(L + 3, H - 32, L + 14, H - 21, 180, 180)
        self.line(L + 8.5, 26, L + 8.5, 37, INK, 1.1)
        self.line(L + 5, 37, L + 12, 37, INK, 1.1)
        self.txt(L + 24, 34, "PARALLAX  Q65", 9.7, "Bold")
        self.txt(R, 34, label.upper(), 8.2, "Bold", SLATE, "end")
        self.line(L, 47, R, 47)
        self.y = 74
        if title:
            self.txt(L, 83, title, 20, "Bold", INK, limit=BODY)
            self.y = 108

    def finish_page(self):
        if self.y > 748:
            self.width_checks.append((self.i, "overflow", round(self.y, 2)))
        self.pages.append((self.i, round(self.y, 1)))
        self.line(L, 751, R, 751)
        self.txt(
            L,
            769,
            "Parallax-Q65 contributors    /    Research report    /    CC BY-SA 4.0",
            8.1,
            "Regular",
            SLATE,
        )
        self.txt(
            R,
            769,
            ("Layout proof   /   " if self.draft else "") + str(self.i),
            8.4,
            "Bold",
            INK,
            "end",
        )
        self.file.showPage()

    def close(self):
        self.finish_page()
        self.file.save()
        print("Page endpoints", self.pages)
        if self.width_checks:
            for item in self.width_checks:
                print("LAYOUT", item)
            raise ValueError("correct the report layout")

    def gap(self, n=5):
        self.y += n

    def heading(self, t):
        self.y += 6
        self.txt(L, self.y, t, 12.5, "Bold", INK, limit=BODY)
        self.y += 20

    def p(self, body, size=10.1, leading=14.9, after=10, face="Regular", color=INK):
        lines = simpleSplit(body, face, size, BODY)
        for line in lines:
            self.txt(L, self.y, line, size, face, color, limit=BODY)
            self.y += leading
        self.y += after

    def note(self, body, after=13):
        self.p(body, 8.7, 12.7, after, color=SLATE)

    def formula(self, text):
        self.box(L, self.y - 10, BODY, 29, "#edf3fa")
        self.txt(L + 12, self.y + 8, text, 10.3, "Bold", BLUE, limit=BODY - 24)
        self.y += 36

    def table(self, header, rows, widths, step=21, size=9.0, left=(0,), strong=()):
        if sum(widths) != BODY:
            raise ValueError(f"wrong table width {sum(widths)}")
        y = self.y - 10
        for i, row in enumerate([header] + rows):
            if i == 0:
                self.box(L, y, BODY, step, SOFT)
            if i in strong:
                self.box(L, y, BODY, step, "#edf3fa")
            x = L
            for j, (text, width) in enumerate(zip(row, widths, strict=True)):
                face = "Bold" if i == 0 or i in strong else "Regular"
                self.txt(
                    x + 6 if j in left else x + width - 6,
                    y + step / 2 + size * 0.33,
                    text,
                    size - 0.36 if not i else size,
                    face,
                    SLATE if i == 0 else INK,
                    "start" if j in left else "end",
                    limit=width - 11,
                )
                x += width
            y += step
            if i:
                self.line(L, y, R, y, "#e1e7ed", 0.5)
        self.y = y + 19

    def fig(self, figure, caption):
        height = BODY * figure.h / figure.width
        self.y -= 9
        self.line(L, self.y, R, self.y)
        figure.draw(self.file, L, H - self.y - height - 1, BODY)
        self.y += height + 1
        self.line(L, self.y, R, self.y)
        self.y += 14
        self.note(caption)

    def reference(self, i, title, reason, url):
        self.txt(L, self.y, f"[{i}]", 8.5, "Bold", SLATE)
        self.txt(L + 28, self.y, title, 9.15, "Bold", BLUE, limit=BODY - 28)
        self.file.linkURL(
            url, (L + 26, H - self.y - 3, R, H - self.y + 10), relative=0, thickness=0
        )
        self.y += 11.9
        for j, line in enumerate(simpleSplit(reason, "Regular", 8.45, BODY - 28)):
            if j:
                self.y += 10.8
            self.txt(L + 28, self.y, line, 8.45, "Regular", SLATE, limit=BODY - 28)
        self.y += 17.5
