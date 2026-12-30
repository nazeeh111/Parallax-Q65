"""Optional audit of private case records after scoring and public seed reveal.

Verify injection labels, solo vetoes and both encoding paths from the original
decoder decisions. Emit only aggregate counts, computational costs and hashes.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from statistics import median

import numpy as np

from parallax import fec

from .verify import ROOT, SITES, check, digest, load, methods, source


@lru_cache(maxsize=2048)
def word_check(bits):
    check(len(bits) == 77 and set(bits) <= set("01"), "word length")
    check(
        np.array_equal(fec.encode(bits), fec.reference(bits)), "independent encoders disagree"
    )
    return list(fec.crc(fec.unpack(bits)))


def hidden(seed, kind, j):
    tag = (b"|payload:" if kind == "main" else b"|hidden:") + str(j).encode()
    value = int.from_bytes(hashlib.sha256(seed + tag).digest(), "big")
    rng = np.random.Generator(np.random.PCG64(value))
    return f"{int.from_bytes(rng.bytes(10), 'big') >> 3:077b}"


def evidence(root, kind):
    field = kind == "field"
    stamp = load(root / "sealed.json")
    total = 784 if field else 1715
    check(
        len(stamp["records"]) == total and stamp["root"] == digest(stamp["records"]),
        "incomplete local ledger",
    )
    out = root / "export"
    if not field and not (out / "reveal.json").is_file():
        out = root / "results"
    reveal = load(out / ("field-reveal.json" if field else "reveal.json"))
    check(stamp["root"] == reveal["root" if field else "record_root"], "incorrect reveal")
    seed = bytes.fromhex(reveal["seed"])
    pin = source("field.json" if field else "freeze.json")
    commitment = load(ROOT / "protocol" / ("field.json" if field else "commitment.json"))
    nonce = hashlib.sha256(seed).hexdigest()
    check(nonce == commitment["seed_sha256" if field else "sha256"], "challenge mismatch")

    def record(name):
        target = (
            root / "cases" / (name + ".json")
            if field
            else root / "cases" / name.split("_")[0] / (name + ".json")
        )
        data = load(target)
        claimed = data.pop("sha256" if field else "record_sha256")
        check(claimed == stamp["records"][name] == digest(data), "changed record")
        check(
            data["case"] == name
            and data["id" if field else "receiver"] == pin
            and data["nonce" if field else "commitment"] == nonce,
            "identity error",
        )
        return data

    return out, stamp, seed, record


def solo_veto(rows, k, word):
    group = k.split("/")[0]
    if group.startswith("both") or not word or k.split("/")[1] not in ("four4", "pair8"):
        return False
    for site in SITES:
        if group.endswith("-omit") and site == "lovell":
            continue
        r = rows[group[0] + "/solo-" + site]
        if r["word"] or r["converged"] or word["bits"] in r["listed"]:
            return True
    return False


def primary(root):
    out, seal, seed, read = evidence(root, "main")
    totals = Counter()
    costs = []
    names = methods()
    seen = set()
    labels = {hidden(seed, "main", i) for i in range(128)}
    check(len(labels) == 128, "repeated random payload")
    arch = read("archive_000")
    check(all(r["word"] is None for r in arch["scores"].values()), "archive status")
    seen.add("archive_000")
    with gzip.open(out / "trials.csv.gz", "rt", newline="") as f:
        for case, it in groupby(csv.DictReader(f), lambda r: r["case"]):
            check(case not in seen, "duplicate case")
            seen.add(case)
            obs = read(case)
            costs.append(obs["cpu_s"])
            scores = obs["scores"]
            group = case.split("_")
            truth = hidden(seed, "main", int(group[1])) if group[0] == "inject" else None
            rows = list(it)
            check(
                {r["method"] for r in rows} == names and len(rows) == len(names),
                "missing methods",
            )
            for r in rows:
                k = r["method"]
                q = scores[k]
                w = q["word"]
                check(
                    len(set(q["listed"])) == len(q["listed"]) == int(r["crc_words"]),
                    "inconsistent candidates",
                )
                check(set(q["converged"]) <= set(q["listed"]), "decoding trace")
                check(
                    int(r["bp_converged"]) == len(q["converged"])
                    and int(r["bp_exact"]) == (truth in q["converged"]),
                    "incorrect iterative match",
                )
                check(
                    int(r["proposed_exact"]) == (truth is not None and q["proposed"] == truth),
                    "proposal label",
                )
                check(int(r["solo_veto"]) == solo_veto(scores, k, w), "solo veto")
                check(
                    float(r["pilot"]) == q["sync"]
                    and int(r["bp_searches"]) == q["attempts"]
                    and int(r["list_trials"]) == q["enumerated"],
                    "published work count",
                )
                check(
                    float(r["score"])
                    == (q["best_score"] if q["best_score"] is not None else -1.0e9),
                    "score",
                )
                check((float(r["gap"]) if r["gap"] else None) == q["gap"], "margin")
                if w is not None:
                    check(
                        w["bits"] == q["proposed"] and w["bits"] in q["listed"],
                        "missing proposal",
                    )
                    check(word_check(w["bits"]) == w["crc_symbols"], "CRC")
                    totals["verified_releases"] += 1
                    if group[0] == "line":
                        totals["line_releases"] += 1
                        if len(set(map(int, fec.encode(w["bits"])))) == 1:
                            totals["line_releases_with_one_data_tone"] += 1
                accepted = bool(w and q["best_score"] > load_cut(out))
                check(
                    int(r["accepted"]) == accepted
                    and int(r["exact"]) == (accepted and w["bits"] == truth),
                    "acceptance label",
                )
                totals["decisions"] += 1
                totals["assignments"] += q["enumerated"]
                totals["bp_searches"] += q["attempts"]
                totals["verified_list_entries"] += len(q["listed"])
    check(seen == set(seal["records"]), "unscored records")
    return dict(
        totals,
        seal=seal["root"],
        records=len(seen),
        distinct_random_payloads=len(labels),
        median_case_cpu_s=median(costs),
        archive_case_cpu_s=arch["cpu_s"],
    )


@lru_cache(maxsize=1)
def load_cut(out):
    return load(out / "calibration.json")["family_candidate"]


def supplemental(root):
    out, seal, seed, read = evidence(root, "field")
    rows = list(csv.DictReader((out / "field.csv").read_text().splitlines()))
    check(
        len(rows) == len(seal["records"]) and set(seal["records"]) == {r["case"] for r in rows},
        "field table",
    )
    counts = Counter()
    labels = {hidden(seed, "field", i) for i in range(64)}
    check(len(labels) == 64, "repeated field payload")
    for row in rows:
        raw = read(row["case"])
        result = raw["result"]
        audit = raw["audit"]
        truth = (
            None
            if row["kind"] in {"split", "noise", "unrelated", "uncoded"}
            else hidden(seed, "field", int(row["pair"]))
        )
        b = result["bits"]
        check(
            bool(b) == bool(int(row["released"])) and row["verdict"] == result["status"],
            "status",
        )
        check(int(row["exact"]) == (bool(b) and b == truth), "wrong exact label")
        check(row["packet_digest"] == raw["packet_digest"], "packet hash")
        if b:
            check(word_check(b) == result["checks"]["crc12"], "CRC")
            check(
                abs(sum(x["vote"] for x in result["stations"]) - result["score"]) < 1.0e-6,
                "vote reuse",
            )
            check(sum(x["vote"] >= 3.0 for x in result["stations"]) >= 4, "missing majority")
            check(all(x["vote"] <= 43.0 for x in result["stations"]), "uncapped station")
            counts["verified_releases"] += 1
        for name in ("first", "local", "guided", "shared", "lattice"):
            c = audit[name]
            check(int(row[name + "_exact"]) == (bool(c) and c == truth), "wrong route label")
            check(int(row[name + "_release"]) == bool(c), "incorrect release flag")
        for label, info in (("packet", audit), ("raw", raw["raw"])):
            for suffix, answers in [
                ("solo", [bool(w) for w in info["solo_words"]]),
                ("solo_exact", [bool(w) and w == truth for w in info["solo_words"]]),
                ("listed", [truth in seq for seq in info["solo_lists"]]),
                ("converged", [bool(seq) for seq in info["solo_converged"]]),
            ]:
                check(
                    len(answers) == 7 and sum(answers) == int(row[label + "_" + suffix]),
                    "solo audit",
                )
        counts["decisions"] += 1
        counts["assignments"] += result["checks"]["assignments"]
        counts["bp_searches"] += result["checks"]["attempts"]
    return dict(
        counts, seal=seal["root"], records=len(rows), distinct_random_payloads=len(labels)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=("main", "field"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = (primary if args.part == "main" else supplemental)(args.folder)
    text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.out:
        with args.out.open("x") as f:
            f.write(text)
    print(text, end="")


if __name__ == "__main__":
    main()
