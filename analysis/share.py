"""Create a shareable 1280 x 640 plot from the figure data and the project font."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .cover import ROOT, cover, trial


def create(output):
    from reportlab.lib.colors import HexColor
    from reportlab.pdfgen.canvas import Canvas

    # Use the report's embedded Vera fonts, including the true minus sign.
    from paper.layout import pm

    figure = cover(trial())
    with TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "card.pdf"
        surface = Canvas(str(pdf), pagesize=(1280, 640), invariant=1)
        surface.setFillColor(HexColor("#0b192d"))
        surface.rect(0, 0, 1280, 640, fill=1, stroke=0)
        figure.draw(surface, 34, 16, 1212)
        surface.setFillColor(HexColor("#f3f7fb"))
        surface.setFont("Bold", 28)
        surface.drawString(75, 574, "Parallax-Q65")
        surface.setFont("Regular", 21)
        surface.setFillColor(HexColor("#b5c8dd"))
        link = "github.com/nazeeh111/Parallax-Q65"
        surface.drawString(1205 - pm.stringWidth(link, "Regular", 21), 575, link)
        surface.setStrokeColor(HexColor("#314861"))
        surface.line(75, 545, 1205, 545)
        surface.showPage()
        surface.save()
        target = str(Path(tmp) / "card")
        subprocess.run(
            ["pdftoppm", "-singlefile", "-r", "72", "-png", str(pdf), target], check=True
        )
        content = Path(target + ".png").read_bytes()
        if not output.exists() or output.read_bytes() != content:
            output.write_bytes(content)


if __name__ == "__main__":
    create(ROOT / "docs/parallax-q65.png")
