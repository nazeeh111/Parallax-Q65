"""Check the precommitted key and every response, including abstentions."""

from __future__ import annotations

import re

import numpy as np

from analysis.stats import fraction
from parallax import fec

from .core import checksum, load, manifest, require, save, signed, unpack


def evaluate(plan, key, submission):
    session = checksum(plan)
    require(checksum(key) == plan["commitment"], "the key does not match the precommitment")
    require(submission["challenge"] == session, "submission is for a different challenge")
    rows = submission["rows"]
    n = len(plan["files"])
    require(len(rows) == len(key["labels"]) == n, "all cases are required, including misses")
    require(sum(t["truth"] is not None for t in key["labels"]) == n // 2, "unbalanced key")
    hits = wrong = false = only = 0
    for i, (row, answer) in enumerate(zip(rows, key["labels"], strict=True)):
        require(row["trial"] == i and row["challenge"] == session, "incorrect case ordering")
        require(
            type(row["veto"]) is bool
            and type(row["solo"]) is int
            and 0 <= row["solo"] <= plan["radios"],
            "invalid solo result",
        )
        require(row["veto"] or row["solo"] == 0, "missing solo veto")
        require(
            type(row["attempts"]) is int
            and 0 < row["attempts"] <= 58 + 49 * plan["radios"]
            and type(row.get("assignments")) is int
            and 0 <= row["assignments"] <= 13276 * (59 + 49 * plan["radios"]),
            "invalid search cost",
        )
        allowed = {
            "recovered",
            "insufficient support",
            "ambiguous list",
            "insufficient modulation",
            "insufficient frequency diversity",
            "conflicting messages",
        }
        b = row["bits"]
        require(
            row["status"] in allowed and (row["status"] == "recovered") == (b is not None),
            "invalid response",
        )
        if b is None:
            require(row["crc"] is None, "checksum without a word")
            continue
        require(type(b) is str and re.fullmatch("[01]{77}", b), "malformed word")
        require(
            list(fec.crc(fec.unpack(b))) == row["crc"]
            and np.array_equal(fec.encode(b), fec.reference(b)),
            "checksum or reconstruction mismatch",
        )
        if answer["truth"] is None:
            false += 1
        elif b == answer["truth"]:
            hits += 1
            only += int(not row["veto"])
        else:
            wrong += 1
    result = {
        "challenge": session,
        "cases": n,
        "snr_db": key["db"],
        "omitted_pilots": key["without_pilots"],
        "exact": fraction(hits, n // 2),
        "exact_without_packet_solo": fraction(only, n // 2),
        "wrong_positive": fraction(wrong, n // 2),
        "null_release": fraction(false, n // 2),
        "submission_sha256": checksum(submission),
    }
    if "offsets_hz" in key:
        result["shared_recording"] = True
    return result


def grade(folder, submitted, out):
    require(not out.exists(), "grade file already exists")
    data = evaluate(
        manifest(folder / "packets"),
        load(folder / "private-answers.json"),
        unpack(load(submitted)),
    )
    save(out, signed(data))
    if data.get("shared_recording"):
        print(
            "These bands share one recording. Correlated interference can narrow intervals spuriously."
        )
    for k, v in [
        ("Exact recoveries", "exact"),
        ("Exact without packet solo", "exact_without_packet_solo"),
        ("Wrong releases on signals", "wrong_positive"),
        ("Releases on noise", "null_release"),
    ]:
        r = data[v]
        print(f"{k}   {r['hits']}/{r['n']}    95% interval {r['low']:.2%} to {r['high']:.2%}")
    print("Scorecard", out)
