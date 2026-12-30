"""Audit the time-disjoint frequency tests after the complete ledger is sealed."""

from __future__ import annotations

import argparse
import csv
import hashlib
from collections import defaultdict
from pathlib import Path

import numpy as np

from .certificates import predicted
from .stats import DRAWS, ROOT, fraction, interval
from .summarize import dump
from .verify import audit_diversity, check, digest, identity, load

POSITIVE = {"clean", "mixed", "outage", "dual"}
LAYERS = [
    ("parent", "", "candidate", "candidate_exact"),
    ("veto", "", "released", "exact"),
    ("notch", "notched_", "candidate", "candidate_exact"),
    ("both", "notched_", "released", "exact"),
]


def words(seed):
    """Independent keyed label reconstruction. Never imports a receiver."""
    labels = []
    for j in range(64):
        entropy = hashlib.sha256(seed + b"|erasure-test:" + str(j).encode("ascii")).digest()
        generator = np.random.Generator(np.random.PCG64(int.from_bytes(entropy, "big")))
        bits = f"{int.from_bytes(generator.bytes(10), 'big'):080b}"[:77]
        labels.append(bits)
    check(len(set(labels)) == 64, "repeated hidden word")
    return labels


def read(root):
    with (root / "diversity.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    index = {(r["case"], r["method"]): r for r in rows}
    check(len(index) == len(rows) == 3800, "incomplete time-disjoint records")
    return index


def attest(root, rows):
    seed = bytes.fromhex(load(root / "diversity-reveal.json")["seed"])
    lock = load(ROOT / "protocol/diversity.json")
    check(hashlib.sha256(seed).hexdigest() == lock["seed_sha256"], "wrong test seed")
    labels = words(seed)
    receipts = [predicted(b) for b in labels]
    total = 0
    for r in rows.values():
        if r["kind"] not in POSITIVE:
            check(not r["word_receipt"], "negative control proof")
            continue
        total += 1
        proof = r["word_receipt"]
        check(bool(proof) == bool(int(r["candidate"])), "missing positive receipt")
        match = proof == receipts[int(r["pair"])]
        check(
            int(r["candidate_exact"]) == match
            and int(r["exact"]) == match * int(r["released"]),
            "label or checksum receipt differs",
        )
    check(total == 896, "wrong number of positive trial branches")
    print("Reconstructed 64 random words and verified 896 positive decision records.")
    return labels


def private_records(raw, root, table, labels):
    """Check every private decision, time-order proof, list veto and raw trial seal."""
    from parallax import fec

    seal = load(root / "diversity-sealed.json")
    pin = load(ROOT / "protocol/diversity.json")
    branches = 0
    for name, h in seal["records"].items():
        item = load(raw / "cases" / (name + ".json"))
        check(item.pop("hash") == h == digest(item), "private trial hash")
        check(
            item["case"] == name
            and item["lock"] == pin["id"]
            and item["nonce"] == pin["seed_sha256"],
            "trial provenance",
        )
        kind, index = name.split("-")
        truth = labels[int(index)] if kind in POSITIVE else None
        for method, decision in item["answers"].items():
            branches += 1
            r = table[name, method]
            check(item["wire"][method] == r["transfer_receipt"], "transfer receipt")
            check(
                int(r["coherent"]) == item["coherent"]
                and int(r["notches"])
                == (item["notches"] if method.startswith("notched_") else 0),
                "station processing",
            )
            before = decision["before"]
            after = decision["after"]
            check(
                int(r["candidate"]) == bool(before)
                and int(r["released"]) == bool(after)
                and int(r["candidate_exact"]) == bool(before and before == truth)
                and (not after or before == after),
                "different word after deletion",
            )
            if before:
                check(
                    decision["crc"] == list(fec.crc(fec.unpack(before)))
                    and np.array_equal(fec.encode(before), fec.reference(before)),
                    "inconsistent codeword",
                )
                if truth is not None:
                    check(predicted(before) == r["word_receipt"], "receipt mismatch")
                g = decision["diversity"]
                check(
                    g["budget"] == 3
                    and g["radius"] == int(r["radius"])
                    and g["agreement"] == float(r["agreement"])
                    and len(g["individual"]) == 7
                    and sum(x >= 1.5 for x in g["individual"])
                    == g["support"]
                    == int(r["support"])
                    and g["passed"] == bool(after),
                    "wrong frequency deletion test",
                )
            else:
                check(
                    decision["crc"] is None and decision["diversity"] is None,
                    "unreleased label",
                )
            for tag, group in (("raw", item["raw"]), ("packet", [decision["solo"]])):
                check(
                    int(r[tag + "_solo"]) == any(g["accepted"] for g in group)
                    and int(r[tag + "_converged"]) == any(g["converged"] for g in group)
                    and int(r[tag + "_listed"]) == any(truth in g["listed"] for g in group),
                    "solo audit mismatch",
                )
            for k in ("calls", "assignments"):
                check(
                    int(r[k]) == decision[k]
                    and int(r["raw_" + k]) == sum(u[k] for u in item["raw"])
                    and int(r["map_solo_" + k]) == decision["solo"].get(k, 0),
                    "work count mismatch",
                )
    check(branches == 3800, "missing individual branch")
    print("Verified 950 private records, all codewords and the full solo exclusions.")


def summarize(rows):
    """One bootstrap index samples all four processing variants, on both wires."""
    groups = defaultdict(set)
    for (event, _), r in rows.items():
        groups[r["kind"]].add(event)
    rng = np.random.default_rng(550032)
    result = {}
    for kind in sorted(groups):
        names = sorted(groups[kind])
        n = len(names)
        draws = rng.integers(n, size=(DRAWS, n))
        any_release = sum(
            any(int(rows[name, "notched_" + k]["released"]) for k in ("phase", "maps"))
            for name in names
        )
        entry = {
            "notches": sum(int(rows[name, "notched_phase"]["notches"]) for name in names),
            "either": fraction(any_release, n),
        }
        for mode in ("phase", "maps"):
            summary = {}
            vectors = {}
            for variant, prefix, decision, hit in LAYERS:
                records = [rows[name, prefix + mode] for name in names]
                releases = np.array([int(r[decision]) for r in records])
                exact = np.array([int(r[hit]) for r in records])
                veto = np.array([int(r["veto"]) for r in records])
                vectors[variant] = exact
                summary[variant] = {
                    "released": fraction(releases.sum(), n),
                    "exact": fraction(exact.sum(), n),
                    "strict": fraction(np.sum(exact * (1 - veto)), n),
                    "wrong": fraction(np.sum(releases - exact), n),
                }
            if kind in POSITIVE:
                delta = vectors["both"] - vectors["parent"]
                lo, hi, count = interval(delta[draws].mean(axis=1))
                summary["paired_gain"] = {
                    "difference": float(np.mean(delta)),
                    "lo": lo,
                    "hi": hi,
                    "draws": count,
                    "new": int((delta > 0).sum()),
                    "lost": int((delta < 0).sum()),
                }
            entry[mode] = summary
        result[kind] = entry
    return result


def collect(raw, root):
    from .collect import copy_verified

    seal = load(raw / "sealed.json")
    info = load(raw / "export/diversity-reveal.json")
    check(
        info["root"] == seal["root"] == digest(seal["records"])
        and len(seal["records"]) == 950
        and info["csv"] == identity(raw / "export/diversity.csv"),
        "incomplete private study",
    )
    root.mkdir(exist_ok=True, parents=True)
    for name in ("diversity.csv", "diversity-reveal.json"):
        copy_verified(raw / "export" / name, root / name)
    copy_verified(raw / "sealed.json", root / "diversity-sealed.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results")
    parser.add_argument("--from-cases", type=Path)
    args = parser.parse_args()
    if args.from_cases:
        collect(args.from_cases, args.root)
    rows = read(args.root)
    labels = attest(args.root, rows)
    if args.from_cases:
        private_records(args.from_cases, args.root, rows, labels)
    summary = args.root / "diversity-summary.json"
    new = summarize(rows)
    if summary.exists():
        check(load(summary) == new, "computed summary differs")
    else:
        dump(summary, new)
    audit_diversity(args.root)


if __name__ == "__main__":
    main()
