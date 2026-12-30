"""Compact, post-seal bit checks for positive trials.

One receipt binds the padded information symbols, both inferred CRC symbols
and all 63 transmitted symbols. No rejected payloads enter these tables. A
receipt permits consistency checks but cannot prove acquisition from IQ.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from .verify import ROOT, check, load, methods, sha


def multiply(a, b):
    """Multiply two polynomials, then reduce by x^6+x+1. No decoder imports."""
    p = 0
    for j in range(6):
        if a >> j & 1:
            p ^= b << j
    for j in range(10, 5, -1):
        if p >> j & 1:
            p ^= 67 << (j - 6)
    return p


def crc(symbols):
    remainder = 0
    for a in symbols:
        for k in range(6):
            feedback = (remainder ^ (a >> k)) & 1
            remainder >>= 1
            if feedback:
                remainder ^= 0xF01
    return [remainder & 63, remainder >> 6]


def payload(seed, part, index):
    label = ("payload:" if part == "main" else "hidden:") + str(index)
    state = hashlib.sha256(seed + b"|" + label.encode("ascii")).digest()
    rng = np.random.Generator(np.random.PCG64(int.from_bytes(state, "big")))
    raw = int.from_bytes(rng.bytes(10), "big")
    return f"{raw:080b}"[:77]


def predicted(bits):
    fields = [int((bits + "0")[j : j + 6], 2) for j in range(0, 78, 6)]
    fields += crc(fields)
    coded = fields[:13]
    for line in (ROOT / "src/parallax/generator.txt").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parity = 0
        for a, b in zip(map(int, line.split()), fields, strict=True):
            parity ^= multiply(a, b)
        coded.append(parity)
    check(len(coded) == 63, "incomplete generator")
    return hashlib.sha256(bytes(fields + coded)).hexdigest()


def measured(bits, inferred):
    return _measured(bits, tuple(inferred))


@lru_cache(maxsize=2048)
def _measured(bits, inferred):
    """Use the original C accumulator, never the independent check above."""
    from parallax.fec import reference, unpack

    symbols = (
        list(map(int, unpack(bits)))
        + list(map(int, inferred))
        + list(map(int, reference(bits)))
    )
    check(len(symbols) == 78 and max(symbols) < 64 and min(symbols) >= 0, "malformed codeword")
    return hashlib.sha256(bytes(symbols)).hexdigest()


def build(part, raw_dir, out):
    from .audit_cases import evidence

    folder, seal, _, read = evidence(raw_dir, part)
    lines = []
    for name in sorted(seal["records"]):
        if part == "main":
            if not name.startswith("inject_"):
                continue
            obs = read(name)
            pairs = [(k, r["word"]) for k, r in obs["scores"].items() if r["word"]]
            receipts = {k: measured(w["bits"], w["crc_symbols"]) for k, w in pairs}
        else:
            if name.split("-")[0] in ("noise", "split", "uncoded", "unrelated"):
                continue
            r = read(name)["result"]
            receipts = {"hub": measured(r["bits"], r["checks"]["crc12"])} if r["bits"] else {}
        groups = {}
        for k, h in receipts.items():
            groups.setdefault(h, []).append(k)
        lines.append([name, {k: sorted(v) for k, v in groups.items()}])
    data = (
        json.dumps(
            {"format": 1, "experiment": part, "seal": seal["root"], "receipts": lines},
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
        + b"\n"
    )
    with out.open("xb") as f:
        with gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as z:
            z.write(data)
    print("Wrote", len(lines), "post-seal cases from", folder)


def attest(root, part):
    field = part == "field"
    prefix = "field-" if field else ""
    seed = bytes.fromhex(load(root / (prefix + "reveal.json"))["seed"])
    seal = load(root / (prefix + "sealed.json"))
    lock = load(ROOT / ("protocol/field.json" if field else "protocol/commitment.json"))
    check(
        hashlib.sha256(seed).hexdigest() == lock["seed_sha256" if field else "sha256"],
        "seed mismatch",
    )
    truth = {i: predicted(payload(seed, part, i)) for i in range(64 if field else 128)}
    check(len(set(truth.values())) == len(truth), "duplicate hidden codeword")
    with gzip.open(root / (prefix + "certificates.json.gz"), "rt", encoding="ascii") as f:
        proof = json.load(f)
    check(
        proof["format"] == 1 and proof["experiment"] == part and proof["seal"] == seal["root"],
        "different certificate cohort",
    )
    answers = {}
    for name, record in proof["receipts"]:
        check(name not in answers and name in seal["records"], "wrong or duplicate trial")
        overview = {}
        for fingerprint, keys in record.items():
            check(sha(fingerprint) and len(keys) > 0, "invalid word receipt")
            for k in keys:
                check(k not in overview, "repeated method")
                overview[k] = fingerprint
        answers[name] = overview
    log = (
        (root / "field.csv").open(newline="")
        if field
        else gzip.open(root / "trials.csv.gz", "rt", newline="")
    )
    observed = set()
    checked = exact = 0
    with log as data:
        for row in csv.DictReader(data):
            name = row["case"]
            if field:
                if row["kind"] in ("noise", "split", "uncoded", "unrelated"):
                    continue
                k, index = "hub", int(row["pair"])
                accepted = int(row["released"])
            else:
                if not name.startswith("inject_"):
                    continue
                k, index = row["method"], int(name.split("_")[1])
                accepted = int(row["accepted"])
            check((name, k) not in observed, "duplicate ledger item")
            observed.add((name, k))
            h = answers[name].get(k)
            check(
                (h is not None) == accepted and (h == truth[index]) == int(row["exact"]),
                "bit verdict mismatch",
            )
            checked += accepted
            exact += int(h == truth[index])
    expected = {
        key
        for key in seal["records"]
        if (
            key.split("-")[0] not in ("noise", "split", "uncoded", "unrelated")
            if field
            else key.startswith("inject_")
        )
    }
    keys = {"hub"} if field else methods()
    check(
        set(answers) == expected and len(expected) == (448 if field else 1152),
        "missing certificate",
    )
    check(observed == {(name, k) for name in expected for k in keys}, "incomplete ledger")
    check(sum(map(len, answers.values())) == checked, "unknown method receipt")
    print(
        part,
        "verified",
        len(truth),
        "random words,",
        len(observed),
        "trial flags,",
        checked,
        "releases,",
        exact,
        "exact",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results")
    parser.add_argument("--part", choices=["main", "field", "both"], default="both")
    parser.add_argument(
        "--from-cases", type=Path, help="build receipts after a complete local reproduction"
    )
    a = parser.parse_args()
    if a.from_cases:
        if a.part == "both":
            parser.error("choose --part main or field when building")
        out = a.root / (("field-" if a.part == "field" else "") + "certificates.json.gz")
        build(a.part, a.from_cases, out)
    for part in ("main", "field") if a.part == "both" else (a.part,):
        attest(a.root, part)


if __name__ == "__main__":
    main()
