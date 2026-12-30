"""After grading, partition waveform hits by the reason for any solo exclusion."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIGNALS = ("clean", "mixed", "outage", "dual")


def partition(rows):
    """One count per noise pair and condition, regardless of the number of solos."""
    groups = defaultdict(dict)
    for r in rows:
        if r["kind"] not in SIGNALS:
            continue
        key = r["kind"], r["epoch"], int(r["pair"])
        if r["method"] in groups[key]:
            raise ValueError("duplicate branch")
        groups[key][r["method"]] = r
    out = defaultdict(Counter)
    for (kind, epoch, _), values in groups.items():
        if set(values) != {"phase", "maps", "notched_phase", "notched_maps"}:
            raise ValueError("the four paired comparisons are required")
        target = any(
            int(r[k]) for r in values.values() for k in ("packet_listed", "raw_listed")
        )
        independent = any(
            int(r[k])
            for r in values.values()
            for k in ("packet_solo", "raw_solo", "packet_converged", "raw_converged")
        )
        final = values["notched_phase"]
        recovered = bool(int(final["exact"]))
        reason = "listed" if target else "other" if independent else "strict"
        if (recovered and reason == "strict") != int(final["strict"]):
            raise ValueError("strict outcome differs")
        for scope in (epoch, "both"):
            item = out[kind, scope]
            item["trials"] += 1
            if recovered:
                item["exact"] += 1
                item[reason] += 1
    return out


def diagnose(root):
    with (root / "diversity.csv").open(newline="") as f:
        return partition(csv.DictReader(f))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results")
    rows = diagnose(parser.parse_args().root)
    print("Final waveform receiver, injected signals in earlier time windows")
    print("Scene   Epoch     Trials    Exact   Listed    Other   Strict")
    for name in SIGNALS:
        for group in ("1151", "1158", "both"):
            r = rows[name, group]
            print(
                f"{name:7} {group:6} {r['trials']:8} {r['exact']:8} {r['listed']:8} {r['other']:8} {r['strict']:8}"
            )
    print("Listed means any solo included the target. Other means a solo accepted")
    print("or converged on a different word with the target absent from all lists.")
    print("With added lines, epoch and carrier placement vary together.")


if __name__ == "__main__":
    main()
