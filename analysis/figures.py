"""Deterministic vector figures for both the repository and the paper."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
INK = "#17212b"
SLATE = "#586675"
LIGHT = "#d4dee8"
SOFT = "#edf1f5"
DARK = "#475565"
WHITE = "#ffffff"
BLUE = "#175bb7"
PALE = "#8cb3dd"
TEAL = "#126c69"
SITES = {
    "dwingeloo": "Dwingeloo",
    "stockert": "Stockert",
    "wsrt": "WSRT",
    "lovell": "Lovell",
    "markii": "Mark II",
    "pickmere": "Pickmere",
    "darnhall": "Darnhall",
}
PILOTS = {1, 9, 12, 13, 15, 22, 23, 26, 27, 33, 35, 38, 46, 50, 55, 60, 62, 66, 69, 74, 76, 85}


class Figure:
    width = 1088

    def __init__(self, h, title, desc):
        self.h = h
        self.title = title
        self.desc = desc
        self.objects = []
        self.rect(0, 0, self.width, h, WHITE)

    def rect(self, x, y, w, h, color):
        self.objects.append(("rect", x, y, w, h, color))

    def text(self, x, y, label, size=16, color=INK, bold=False, anchor="start"):
        self.objects.append(("text", x, y, str(label), size, color, bold, anchor))

    def line(self, x, y, a, b, color=LIGHT, width=1):
        self.objects.append(("line", x, y, a, b, color, width))

    def dot(self, x, y, r, fill=BLUE, stroke=None, width=0):
        self.objects.append(("dot", x, y, r, fill, stroke or fill, width))

    def key(self, x, y, color, label):
        self.rect(x, y - 11, 11, 11, color)
        self.text(x + 18, y, label, 15, SLATE)

    def rule(self, y):
        self.line(32, y, 1056, y)

    def svg(self):
        top = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.h}" role="img" aria-labelledby="title desc">'
        parts = [
            top,
            f'<title id="title">{escape(self.title)}</title>',
            f'<desc id="desc">{escape(self.desc)}</desc>',
            '<g font-family="Arial,Helvetica,sans-serif" style="font-variant-numeric:tabular-nums">',
        ]
        for kind, *a in self.objects:
            x, y, *v = a
            if not -1 <= x <= 1089 or not -1 <= y <= self.h + 1:
                raise ValueError("coordinate outside figure")
            pos = f'x="{x:.2f}" y="{y:.2f}"'
            if kind == "text":
                s, n, c, b, w = v
                tag = f'<text {pos} font-size="{n}" fill="{c}" font-weight="{700 if b else 400}" text-anchor="{w}">{escape(s)}</text>'
            elif kind == "rect":
                w, h, c = v
                tag = f'<rect {pos} width="{w:.2f}" height="{h:.2f}" fill="{c}"/>'
            elif kind == "line":
                u, t, c, w = v
                tag = f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{u:.2f}" y2="{t:.2f}" stroke="{c}" stroke-width="{w}"/>'
            else:
                r, c, s, w = v
                tag = f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{c}" stroke="{s}" stroke-width="{w}"/>'
            parts.append(tag)
        return "\n".join(parts + ["</g>", "</svg>", ""])

    def draw(self, canvas, x, y, width):
        """Use a ReportLab canvas with the same geometry as the standalone SVG."""
        from reportlab.lib.colors import HexColor

        canvas.saveState()
        canvas.translate(x, y)
        canvas.scale(width / self.width, width / self.width)
        for kind, u, v, *a in self.objects:
            v = self.h - v
            if kind == "text":
                s, n, c, b, w = a
                canvas.setFillColor(HexColor(c))
                canvas.setFont("Bold" if b else "Regular", n)
                draw = {
                    "start": canvas.drawString,
                    "middle": canvas.drawCentredString,
                    "end": canvas.drawRightString,
                }[w]
                draw(u, v, s)
            elif kind == "rect":
                w, h, c = a
                canvas.setFillColor(HexColor(c))
                canvas.rect(u, v - h, w, h, fill=1, stroke=0)
            elif kind == "line":
                m, t, c, w = a
                canvas.setStrokeColor(HexColor(c))
                canvas.setLineWidth(w)
                canvas.line(u, v, m, self.h - t)
            else:
                r, c, s, w = a
                canvas.setFillColor(HexColor(c))
                canvas.setStrokeColor(HexColor(s))
                canvas.setLineWidth(w)
                canvas.circle(u, v, r, fill=1, stroke=int(w > 0))
        canvas.restoreState()


def demo(data):
    replay = "replication" in data
    if replay:
        p = data["replication"]
        if (
            p["case"] != "faint-000"
            or p["mismatches"]
            or not p["comparison"]["strict_network_only"]
            or p["comparison"]["menu_near"]
        ):
            raise ValueError("expected the registered faint-000 observation")
    elif data.get("simulation") != "pilotless" or data["simulation_check"] != "77 of 77 bits":
        raise ValueError("expected the default pilot-outage run")
    rows = data["stations"]
    if len(rows) != 7 or any(r["solo"] for r in rows) or not data["lattice_same"]:
        raise ValueError("demo verdict changed")
    f = Figure(
        436,
        "Pilotless injection in recorded noise"
        if replay
        else "Pilotless recovery in a simulated event",
        "Seven local pilot peaks disagree. Frequency offsets selected by the common data search coincide. Each row marks the recovered tone rank in the 63 data slots.",
    )
    f.text(32, 39, "Seven radios, no transmitted pilots", 26, INK, True)
    caption = (
        "Injection in recorded noise   /   faint-000"
        if replay
        else "Simulated input   /   Q65-120B"
    )
    f.text(1056, 38, caption, 16, SLATE, False, "end")
    f.text(
        32,
        68,
        "The hub recovered all 77 bits. No radio decoded alone. Each station sent 8,192 bytes.",
        18,
        SLATE,
    )
    f.rule(87)
    f.text(32, 116, "Radio", 16, SLATE, True)
    f.text(146, 116, "Carrier offset  (Hz)", 17, INK, True)
    f.text(534, 116, "Rank of the recovered tone", 17, INK, True)
    f.text(1056, 116, "Vote", 16, SLATE, True, "end")
    start, span = 146, 333
    for k in (-9, -6, -3, 0, 3, 6, 9):
        x = start + (k + 9) * span / 18
        f.line(x, 134, x, 353, SOFT, 1.6)
        f.text(x, 376, str(k).replace("-", "−"), 14, SLATE, False, "middle")
    colors = {"a": BLUE, "b": PALE, "d": "#e3e9ef", "p": DARK, "-": WHITE}
    for i, r in enumerate(rows):
        v = 150 + 31 * i
        f.text(32, v + 5, f"Radio {i + 1:02d}", 16)
        a, b = [start + (r[k]["frequency_hz"] + 9) * span / 18 for k in ("local", "selected")]
        f.line(a, v, b, v, "#a0adbd", 2.4)
        f.dot(a, v, 5, WHITE, SLATE, 1.8)
        f.dot(b, v, 5)
        for j, k in enumerate(r["slots"]):
            f.rect(534 + j * 5.2, v - 9, 4.25, 18, colors[k])
        f.text(1056, v + 6, f"{r['vote']:.1f}", 17, INK, True, "end")
    for x, s in [(534, "0 s"), (755, "56.7"), (975, "113.3 s")]:
        f.text(
            x,
            376,
            s,
            14,
            SLATE,
            False,
            "start" if x == 534 else "end" if x == 975 else "middle",
        )
    f.dot(38, 405, 5, WHITE, SLATE, 1.8)
    f.text(50, 410, "First local peak", 15, SLATE)
    f.dot(205, 405, 5)
    f.text(217, 410, "Selected for the word", 15, SLATE)
    for x, c, s in [
        (534, BLUE, "First"),
        (606, PALE, "2–5"),
        (672, colors["d"], "Below fifth"),
        (790, DARK, "Empty pilot slot"),
    ]:
        f.key(x, 410, c, s)
    return f


def coverage(headers, ep, site, origin):
    # Independent time-mask reconstruction at the nominal alignment.
    ids = [
        k for k in headers if Path(k).name.startswith(site + "_") and "_11_" + ep[2:] + "_" in k
    ]
    if not ids:
        raise ValueError("missing headers")
    gaps = [
        (a / 250000 - 0.125, (a + n) / 250000 + 0.125)
        for k in ids
        for a, n in headers[k]["gaps"]
    ]
    for i in range(85):
        lo = origin + i * 4 / 3
        hi = lo + 255 / 192
        missing = any(hi >= a and lo < b for a, b in gaps)
        yield "-" if missing else "p" if i + 1 in PILOTS else "d"


def observations(root):
    a = json.loads((root / "archive.json").read_bytes())
    headers = json.loads((ROOT / "protocol/headers.json").read_bytes())
    f = Figure(
        456,
        "Exposure and single-radio pilot ranks for 17 October 2026",
        "At 11:51 the four e-MERLIN receivers had only 28 intact data slots. All stations had 63 at 11:58. No solo pilot passed the family threshold.",
    )
    f.text(32, 38, "What each telescope recorded", 26, INK, True)
    f.text(1056, 37, "17 October 2026   /   UTC", 16, SLATE, False, "end")
    f.text(
        32,
        67,
        "Bars show available slots at the predicted time. A smaller p means stronger pilot evidence.",
        18,
        SLATE,
    )
    f.rule(86)
    f.text(32, 126, "Telescope", 16, SLATE, True)
    for i, (code, epoch) in enumerate([("1151", "11:51"), ("1158", "11:58")]):
        x = 192 + 447 * i
        f.text(x, 114, epoch, 18, INK, True)
        f.text(x + 326, 114, "Data", 15, SLATE, True, "end")
        f.text(x + 410, 114, "Pilot p", 15, SLATE, True, "end")
        for j, site in enumerate(SITES):
            obs = a["stations"][code + "/" + site]
            slots = list(coverage(headers, code, site, obs["nominal_onset_s"]))
            if (
                slots.count("d") != obs["exposure"]["data"]["intact"]
                or slots.count("p") != obs["exposure"]["pilot"]["intact"]
            ):
                raise ValueError("exposure reconstruction failed")
            row = a["rows"][str(i) + "/solo-" + site]
            v = 150 + 35 * j
            if i == 0:
                f.text(32, v + 5, SITES[site], 17)
            for k, c in enumerate(slots):
                f.rect(x + k * 3.06, v - 9, 2.43, 18, {"d": PALE, "p": DARK, "-": SOFT}[c])
            f.text(x + 326, v + 5, str(slots.count("d")), 17, INK, False, "end")
            f.text(
                x + 410,
                v + 5,
                f"{row['p_sync_family']:.3f}",
                16,
                INK,
                row["local_detection"],
                "end",
            )
    f.rule(386)
    f.key(32, 421, PALE, "Data slot")
    f.key(149, 421, DARK, "Pilot slot")
    f.key(264, 421, SOFT, "Missing")
    f.text(
        1056,
        421,
        "Family threshold  0.010    /    No pilot crossed it",
        16,
        SLATE,
        False,
        "end",
    )
    return f


def sensitivity(root):
    with (root / "sensitivity.csv").open(newline="") as stream:
        values = {r["method"]: r for r in csv.DictReader(stream) if r["gate"] == "matched"}
    keys = ["pair1", "pair2", "four1", "pair4", "four2", "fixed", "pair8", "four4", "central"]
    labels = [
        "2 maps × 1 bit",
        "2 maps × 2 bits",
        "4 maps × 1 bit",
        "2 maps × 4 bits",
        "4 maps × 2 bits",
        "Fixed 8 bit",
        "2 maps × 8 bits",
        "4 maps × 4 bits",
        "Raw central",
    ]
    f = Figure(
        568,
        "Bandwidth and sensitivity of single-epoch estimators",
        "Leftward is more sensitive. Each point interpolates half recovery at the same nominal one percent candidate false-alarm setting. Intervals include calibration and paired injections.",
    )
    f.text(32, 39, "How much signal does each receiver need?", 25, INK, True)
    f.text(1056, 37, "Injections   /   128 paired slices", 16, SLATE, False, "end")
    f.text(
        32,
        68,
        "50% recovery in dB at a nominal 1% candidate false-alarm rate. Farther left is more sensitive.",
        18,
        SLATE,
    )
    f.rule(89)
    f.text(32, 122, "Packet", 16, SLATE, True)
    f.text(252, 122, "Bytes", 16, SLATE, True, "end")
    for j, (k, label) in enumerate(zip(keys, labels, strict=True)):
        v = 159 + 37 * j
        if k == "four4":
            f.rect(24, v - 17, 1040, 34, "#eff5fc")
        f.text(32, v + 6, label, 17, INK, k == "four4")
        b = values["0/" + k]["bytes_per_radio_epoch"]
        f.text(252, v + 6, f"{int(b):,}" if b else "—", 16, SLATE, False, "end")
    for i in (0, 1):
        x = 300 + 390 * i
        span = 284

        def at(v):
            if not -34.5 <= float(v) <= -30:
                raise ValueError("update the shared sensitivity axes for this dataset")
            return x + (float(v) + 34.5) * span / 4.5

        f.text(x, 122, ["11:51 UTC", "11:58 UTC"][i], 17, INK, True)
        for level in range(-34, -29):
            u = at(level)
            f.line(u, 137, u, 472, "#dfe6ed", 1)
            f.text(u, 497, str(level).replace("-", "−"), 15, SLATE, False, "middle")
        for j, k in enumerate(keys):
            r = values[f"{i}/{k}"]
            v = 159 + 37 * j
            if not r["snr50_db"]:
                f.text(x + span / 2, v + 5, "Outside grid", 15, SLATE, False, "middle")
                continue
            color = BLUE if k == "four4" else TEAL if k == "central" else DARK
            if r["snr50_lo"]:
                lo, hi = at(r["snr50_lo"]), at(r["snr50_hi"])
                f.line(lo, v, hi, v, color, 2.5)
                for u in [lo, hi]:
                    f.line(u, v - 5, u, v + 5, color, 1.5)
            f.dot(at(r["snr50_db"]), v, 4.65, color)
            f.text(
                x + 352,
                v + 5,
                f"{float(r['snr50_db']):.2f}".replace("-", "−"),
                16,
                color,
                k == "four4",
                "end",
            )
    f.rule(515)
    f.text(
        32,
        546,
        "Whiskers show the central 95% of finite paired bootstrap crossings. Actual false-alarm counts vary by method.",
        16,
        SLATE,
    )
    return f


def deletion(sample):
    """Display a fixed-word certificate. Changing q never reruns the decoder."""
    gate = sample["diversity"]
    curve = sample["frequency_loss"]
    scores = curve["array"]
    radios = curve["stations"]
    support = [sum(values[j] >= 1.5 for values in radios) for j in range(65)]
    radius = max(i for i, v in enumerate(scores) if v >= 5 and support[i] >= 2)
    if not (
        sample["bits"]
        and sample["simulation"] == "pilotless"
        and 4 <= radius <= 19
        and max(scores) <= 30
        and radius == gate["radius"]
    ):
        raise ValueError("use the default pilotless example for the frequency illustration")
    f = Figure(
        414,
        "Frequency deletion test on a simulated pilotless message",
        f"The original word passes the tone-order check after losing any {radius} data tones per radio. Removing one more can cause it to fail. The radio measurements and the chosen tracks stay fixed.",
    )
    f.text(32, 40, "How much evidence survives?", 25, INK, True)
    f.text(1056, 38, "Simulation   /   Seven radios, no pilots", 16, SLATE, False, "end")
    f.text(
        32,
        69,
        "Remove each radio’s most helpful frequencies. A repeated tone loses all its occurrences together.",
        18,
        SLATE,
    )
    f.rule(89)
    f.text(32, 120, "Worst remaining order score", 17, INK, True)

    def x(j):
        return 77 + 30.2 * j

    def y(level):
        return 337 - 6.35 * level

    for level in (0, 5, 10, 15, 20, 25, 30):
        v = y(level)
        f.text(58, v + 5, level, 15, TEAL if level == 5 else SLATE, level == 5, "end")
        f.line(69, v, 696, v, TEAL if level == 5 else LIGHT, 1.75 if level == 5 else 1)
    for j in range(21):
        v = max(0, scores[j])
        if j:
            f.line(
                x(j - 1),
                y(max(0, scores[j - 1])),
                x(j),
                y(v),
                BLUE if j <= radius else DARK,
                2.8,
            )
        if j in (0, 3, 6, 10, radius, 17, 20):
            f.text(
                x(j), 361, j, 15, INK if j in (3, radius) else SLATE, j in (3, radius), "middle"
            )
        f.dot(
            x(j),
            y(v),
            5.3 if j in (3, radius) else 3.8,
            BLUE if j <= radius else WHITE,
            BLUE if j <= radius else DARK,
            2,
        )
    f.text(378, 394, "Maximum number removed at each radio", 16, SLATE, False, "middle")
    f.line(722, 105, 722, 393)
    for u, label in ((766, "Lost"), (905, "Score"), (1056, "Radios")):
        f.text(u, 120, label, 16, SLATE, True, "start" if u == 766 else "end")
    for i, j in enumerate((0, 3, radius, radius + 1, 20)):
        v = 158 + 34 * i
        if j == radius:
            f.rect(747, v - 22, 317, 33, "#eff5fc")
        for u, t in (
            (766, str(j)),
            (905, f"{scores[j]:.2f}"),
            (1056, f"{support[j]} of {len(radios)}"),
        ):
            f.text(
                u,
                v,
                t,
                17,
                BLUE if j == radius else INK,
                j == radius,
                "start" if u == 766 else "end",
            )
    f.line(748, 316, 1056, 316)
    f.text(754, 345, "Pass requires a score of 5", 17, INK, True)
    f.text(754, 370, "and at least two radios with", 16, SLATE)
    f.text(754, 392, "individual scores of 1.5 or more.", 16, SLATE)
    return f


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=ROOT / "results")
    ap.add_argument("--demo", type=Path, default=ROOT / "work/example/decision.json")
    ap.add_argument("--out", type=Path, default=ROOT / "docs")
    ap.add_argument("--partial", action="store_true")
    a = ap.parse_args()
    figures = {
        "observations": observations(a.root),
        "pilotless": demo(json.loads(a.demo.read_bytes())),
        "deletion": deletion(json.loads(a.demo.read_bytes())),
    }
    if not a.partial:
        figures["sensitivity"] = sensitivity(a.root)
    a.out.mkdir(parents=True, exist_ok=True)
    for name, obj in figures.items():
        (a.out / (name + ".svg")).write_text(obj.svg(), encoding="utf-8")
        print(name, len(obj.objects), "primitives")


if __name__ == "__main__":
    main()
