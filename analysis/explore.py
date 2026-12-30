"""Read-only, no-install comparison of measured payload budgets."""

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODES = {"1151": "0", "1158": "1", "both": "both"}
LABELS = {
    "fixed": "fixed peak",
    "pair1": "2 × 1 bit",
    "four1": "4 × 1 bit",
    "pair2": "2 × 2 bits",
    "four2": "4 × 2 bits",
    "pair4": "2 × 4 bits",
    "pair8": "2 × 8 bits",
    "four4": "4 × 4 bits",
    "mean": "2 × 8 mean",
}


def table(root, filename):
    with (root / filename).open(newline="") as f:
        return list(csv.DictReader(f))


def split_comparison(root, group, budget, level):
    """Integrated candidate recovery, conditional on all 498 observed blanks."""
    eligible = []
    for row in table(root, "calibration-splits.csv"):
        g, method = row["method"].split("/")
        cost = row["bytes_per_radio_epoch"]
        if g == group and cost and int(cost) <= budget:
            eligible.append((int(cost), method, row))
    if not eligible:
        print("No tested packet meets this budget in this configuration.")
        return
    print("Each method averages 1% false candidates over all 199/299 blank splits.")
    print(
        "Bytes   Packet           Mean hit   50% dB    95% interval      Gain of 4 × 4 bits (dB)"
    )

    def triplet(row, x, low, high):
        if not row[x]:
            return "—"
        bounds = f"[{float(row[low]):.2f}, {float(row[high]):.2f}]" if row[low] else "—"
        return f"{float(row[x]):6.2f}   {bounds}"

    for cost, method, r in sorted(eligible):
        crossing = triplet(r, "snr50_db", "snr50_lo", "snr50_hi")
        gain = (
            "reference"
            if method == "four4"
            else triplet(r, "gain_for_reference_db", "gain_lo", "gain_hi")
        )
        print(
            f"{cost:5}   {LABELS[method]:13}  {float(r[f'hit_at_{level}']):8.1%}   {crossing:<26} {gain}"
        )
    print("Mean hit requires all 77 bits. Intervals use paired bootstrap resampling.")
    print("Positive gain favors the 8,192-byte four-map reference over that row.")
    print("Averaging does not change the original decisions or set a field threshold.")


def compare(root, epoch, budget, level, gate, omit, subset):
    group = MODES[epoch] + ("-omit" if omit else "")
    print(
        "Noise window",
        epoch,
        "UTC" if epoch != "both" else "epochs",
        "without Lovell" if omit else "with all seven stations",
    )
    print(f"At {level} dB per station in 2,500 Hz, {subset} channel draws. Gate is {gate}.")
    if gate == "splits":
        return split_comparison(root, group, budget, level)
    counts = {
        r["method"]: r
        for r in table(root, "curves.csv")
        if int(r["snr_db"]) == level and r["stratum"] == subset
    }
    sizes = table(root, "sensitivity.csv")
    eligible = []
    for r in sizes:
        g, method = r["method"].split("/")
        if g != group or r["gate"] != gate or not r["bytes_per_radio_epoch"]:
            continue
        cost = int(r["bytes_per_radio_epoch"])
        if cost <= budget:
            eligible.append((cost, method, r))
    if not eligible:
        print("No tested packet meets this budget in this configuration.")
        return
    print(
        "Bytes   Packet         Correct         95% interval     FA / 299    50% dB     95% dB interval"
    )
    score = "matched" if gate == "matched" else "exact"
    for cost, m, r in sorted(eligible, key=lambda x: x[:2]):
        cell = counts[r["method"]]
        k = cell[score] + "/" + cell["n"]
        interval = f"{float(cell[score + '_lo']):.1%} – {float(cell[score + '_hi']):.1%}"
        fa = r["false_alarms"] + "/299"
        # The full-sample crossing does not describe either individual stratum.
        point = "—"
        bounds = "—"
        if subset == "all" and r["snr50_db"]:
            point = f"{float(r['snr50_db']):.2f}"
            if r["snr50_lo"]:
                bounds = f"[{float(r['snr50_lo']):.2f}, {float(r['snr50_hi']):.2f}]"
        print(
            f"{cost:5}   {LABELS[m]:13}  {k:<11}  {interval:<17}  {fa:>7}    {point:>7}     {bounds}"
        )
    print(
        "Bytes include metadata for one telescope and one transmission. Repeats require two packets."
    )
    print("FA counts held-out noise triggers. More negative 50% dB means better sensitivity.")
    if gate == "matched":
        print(
            "This diagnostic uses the top candidate at a nominal 1% test. It omits the operational margin and score floor."
        )
    else:
        print("A correct result passed the family-wide gates and matched all 77 bits.")
    if subset != "all":
        print("Sensitivity interpolation is available for the full sample only.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--epoch", choices=tuple(MODES), default="1158")
    p.add_argument("--max-bytes", type=int, default=8192)
    p.add_argument(
        "--snr", type=int, choices=(-36, -34, -33, -32, -31, -30, -29, -28, -26), default=-32
    )
    p.add_argument(
        "--gate",
        choices=("matched", "operational", "splits"),
        default="operational",
        help="splits averages the candidate gate over all calibration partitions",
    )
    p.add_argument("--without-lovell", action="store_true")
    p.add_argument("--subset", choices=("all", "nominal", "stress"), default="all")
    a = p.parse_args()
    if a.gate == "splits" and a.subset != "all":
        p.error("the split analysis covers all channel draws together, use --subset all")
    compare(ROOT / "results", a.epoch, a.max_bytes, a.snr, a.gate, a.without_lovell, a.subset)


if __name__ == "__main__":
    main()
