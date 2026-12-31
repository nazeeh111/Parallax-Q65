"""Draw the GitHub figure directly from an independently replayed trial."""

import csv
import json
from pathlib import Path

from .figures import ROOT, Figure
from .verify import check


def trial():
    html = (ROOT / "docs/faint-000.html").read_text()
    sample = json.loads(html.split('id="data">')[1].split("</script>")[0])
    with (ROOT / "results/field.csv").open(newline="") as stream:
        record = next(r for r in csv.DictReader(stream) if r["case"] == "faint-000")
    check(
        sample["replication"]["comparison"]["packet_digest"] == record["packet_digest"]
        and record["exact"] == record["strict_network_only"] == "1"
        and record["raw_solo"] == record["packet_solo"] == record["menu_near"] == "0"
        and record["bytes"] == str(7 * 8192)
        and float(record["nominal_db"]) == -32
        and len(sample["bits"]) == 77
        and len(sample["stations"]) == 7
        and all(r["selected"]["frequency_hz"] == 3 for r in sample["stations"]),
        "different field replay",
    )
    return sample


def cover(sample):
    bits = sample["bits"]
    fig = Figure(
        466,
        "Seven radios. One message.",
        "Trial faint-000. A simulated pilotless signal in recorded noise. The first local "
        "frequency estimates span nearly 18 Hz. All seven joint fits select +3 Hz. "
        "The array recovered every bit. No individual receiver decoded the word.",
    )
    ink, muted, dim, sky = "#f3f7fb", "#b5c8dd", "#314861", "#0b192d"
    teal, peach = "#58e7d5", "#ffba80"
    fig.rect(0, 0, 1088, 466, sky)
    fig.text(38, 48, "PILOTLESS INJECTION     /     FAINT-000", 16, teal, True)
    fig.text(1050, 48, "8 KiB per radio", 20, ink, True, "end")
    fig.text(36, 105, "Seven radios. One message.", 46, ink, True)
    fig.text(
        38, 140, "Simulated signal at −32 dB per site in recorded telescope noise", 22, muted
    )
    fig.line(38, 168, 1050, 168, dim)
    fig.line(769, 192, 769, 433, dim)
    fig.dot(46, 200, 5, peach)
    fig.text(60, 206, "First local peak", 18, ink)
    fig.dot(240, 200, 5, teal)
    fig.text(254, 206, "Joint fit at +3 Hz", 18, ink)
    fig.text(732, 206, "Residual frequency (Hz)", 17, muted, False, "end")

    def x(hz):
        return 108 + (hz + 9) * 34

    for tick in range(-9, 10, 3):
        fig.line(x(tick), 224, x(tick), 402, dim if tick != 3 else "#2e948f", 1.5)
        fig.text(
            x(tick),
            433,
            f"{tick:+d}" if tick else 0,
            17,
            teal if tick == 3 else muted,
            tick == 3,
            "middle",
        )
    for i, r in enumerate(sample["stations"]):
        y = 235 + i * 26
        fig.text(39, y + 6, f"{i + 1:02d}", 16, muted)
        a = x(r["local"]["frequency_hz"])
        b = x(r["selected"]["frequency_hz"])
        fig.line(a, y, b, y, "#7394b4", 2.4)
        fig.dot(a, y, 5.5, peach)
        fig.dot(b, y, 5.5, teal)
    fig.text(810, 216, "77 / 77", 35, ink, True)
    fig.text(810, 244, "bits recovered together", 18, muted)
    for k, bit in enumerate(bits):
        fig.rect(811 + k % 11 * 21, 264 + k // 11 * 20, 16, 15, teal if bit == "1" else dim)
    fig.text(810, 433, "0 individual decodes", 19, ink, True)
    return fig


if __name__ == "__main__":
    path = Path("docs/array.svg")
    content = cover(trial()).svg()
    if not path.exists() or path.read_text() != content:
        path.write_text(content)
