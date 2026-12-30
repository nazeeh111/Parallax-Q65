"""Certify and summarize the post-failure control experiment without target IQ."""

from __future__ import annotations

import argparse
import csv
import hashlib
from collections import Counter
from pathlib import Path

import numpy as np

from .certificates import predicted
from .stats import DRAWS, ROOT, fraction, interval
from .summarize import dump
from .verify import audit_interference, check, digest, identity, load

KINDS = ("blank", "fixed", "sweep", "flutter", "clean", "mixed", "outage")
SIGNALS = ("clean", "mixed", "outage")
METHODS = ("phase", "maps")
LAYERS = (
    ("plain", "", "initial"),
    ("order", "", "released"),
    ("filter", "filtered_", "initial"),
    ("both", "filtered_", "released"),
)


def oracle(seed, j):
    # Same test labels as the follow-up generator, without importing it.
    value = hashlib.sha256(seed + b"|modulation-word:" + str(j).encode("ascii")).digest()
    rng = np.random.Generator(np.random.PCG64(int.from_bytes(value, "big")))
    return f"{int.from_bytes(rng.bytes(10), 'big') >> 3:077b}"


def read(root):
    with (root / "interference.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    idx = {(r["kind"], r["method"], int(r["pair"])): r for r in rows}
    check(len(idx) == len(rows) == 2880, "follow-up counts")
    return idx


def attest(root):
    seed = bytes.fromhex(load(root / "interference-reveal.json")["seed"])
    pin = load(ROOT / "protocol/interference.json")
    check(hashlib.sha256(seed).hexdigest() == pin["seed_sha256"], "incorrect follow-up reveal")
    words = [predicted(oracle(seed, i)) for i in range(96)]
    check(len(set(words)) == 96, "repeated follow-up test word")
    n = 0
    for (kind, _, j), r in read(root).items():
        proof = r["word_receipt"]
        if kind in SIGNALS:
            check(bool(proof) == bool(int(r["initial"])), "missing codeword proof")
            check((proof == words[j]) == int(r["initial_exact"]), "wrong reference")
            check(
                int(r["exact"]) == (int(r["released"]) and proof == words[j]),
                "wrong bit verdict",
            )
            n += 1
        else:
            check(not proof, "negative control payload")
    check(n == 1152, "unexpected positive case count")
    print("Reconstructed 96 additional payloads and checked 1,152 positive-trial flags.")


def independent(raw, root):
    """Only for the operator with the completed private records, after sealing."""
    from parallax import fec

    sealed = load(root / "interference-sealed.json")
    lock = load(ROOT / "protocol/interference.json")
    rows = read(root)
    count = Counter()
    for name, expected in sealed["records"].items():
        entry = load(raw / "cases" / (name + ".json"))
        check(entry.pop("hash") == expected == digest(entry), "changed follow-up record")
        check(
            entry["case"] == name
            and entry["lock"] == lock["id"]
            and entry["nonce"] == lock["seed_sha256"],
            "wrong measurement",
        )
        kind, j = name.split("-")
        for label, decision in entry["answers"].items():
            r = rows[kind, label, int(j)]
            check(entry["wire"][label] == r["transfer_receipt"], "changed transfer receipt")
            check(
                decision["attempts"] == int(r["calls"])
                and decision["assignments"] == int(r["assignments"]),
                "work count differs",
            )
            check(
                bool(decision["candidate"]) == int(r["initial"])
                and bool(decision["accepted"]) == int(r["released"]),
                "incorrect release status",
            )
            if decision["candidate"] is not None:
                b = decision["candidate"]
                check(
                    list(fec.crc(fec.unpack(b))) == decision["crc"]
                    and (fec.reference(b) == fec.encode(b)).all(),
                    "bad follow-up codeword",
                )
                check(
                    decision["accepted"] is None or decision["accepted"] == b,
                    "substituted word after veto",
                )
                if kind in SIGNALS:
                    check(predicted(b) == r["word_receipt"], "changed word receipt")
                check(
                    float(r["agreement"]) == decision["test"]["agreement"],
                    "order statistic mismatch",
                )
                check(
                    int(r["support"]) == sum(v >= 1.5 for v in decision["test"]["individual"]),
                    "insufficient individual evidence",
                )
            count["verified_primary_searches"] += 1
            count["uncensored_assignments"] += int(r["assignments"])
            count["uncensored_decoder_calls"] += int(r["calls"])
    check(count["verified_primary_searches"] == 2880, "private result count")
    print(
        "Verified 720 private interference records, both wire paths and all candidate re-encodings."
    )


def summarize(root):
    all_rows = read(root)
    result = {}
    rng = np.random.default_rng(7272589)
    draws = rng.integers(96, size=(DRAWS, 96))
    for kind in KINDS:
        n = 144 if kind == "blank" else 96
        group = {}
        for mode in METHODS:
            entry = {}
            vectors = {}
            for name, prefix, col in LAYERS:
                records = [all_rows[kind, prefix + mode, j] for j in range(n)]
                release = np.array([int(r[col]) for r in records])
                label = "initial_exact" if col == "initial" else "exact"
                exact = np.array([int(r[label]) for r in records])
                vectors[name] = exact
                entry[name] = {
                    "released": fraction(release.sum(), n),
                    "exact": fraction(exact.sum(), n),
                    "wrong": fraction((release - exact).sum(), n),
                }
            if kind in SIGNALS:
                gain = vectors["both"] - vectors["plain"]
                lo, hi, finite = interval(gain[draws].mean(axis=1))
                entry["paired_gain"] = {
                    "difference": float(gain.mean()),
                    "lo": lo,
                    "hi": hi,
                    "draws": finite,
                    "new": int((gain == 1).sum()),
                    "lost": int((gain == -1).sum()),
                }
            group[mode] = entry
        group["station_projections"] = sum(
            int(all_rows[kind, "filtered_phase", j]["removed"]) for j in range(n)
        )
        result[kind] = group
    dump(root / "interference-summary.json", result)


def collect(src, root):
    from .collect import copy_verified

    seal = load(src / "sealed.json")
    info = load(src / "export/interference-reveal.json")
    check(
        seal["root"] == info["root"] == digest(seal["records"]) and len(seal["records"]) == 720,
        "invalid follow-up ledger",
    )
    check(info["csv"] == identity(src / "export/interference.csv"), "wrong export digest")
    root.mkdir(exist_ok=True, parents=True)
    for f in ("interference-reveal.json", "interference.csv"):
        copy_verified(src / "export" / f, root / f)
    copy_verified(src / "sealed.json", root / "interference-sealed.json")
    independent(src, root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results")
    parser.add_argument(
        "--from-cases",
        type=Path,
        help="collect a finished follow-up and inspect its local receipts",
    )
    args = parser.parse_args()
    root = args.root
    if args.from_cases:
        collect(args.from_cases, root)
    attest(root)
    summarize(root)
    audit_interference(root)


if __name__ == "__main__":
    main()
