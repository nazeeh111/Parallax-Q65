"""Packet-only participant. The solver receives one randomized event at a time."""

from __future__ import annotations

import sys

from field.receiver import decode
from field.score import boundary

from .core import checksum, digest, load, manifest, name, require, save, signed, unpack


def decision(folder, session, i, hashes):
    frames = [(folder / name(i, j)).read_bytes() for j in range(len(hashes))]
    require([digest(b) for b in frames] == hashes, "packet changed during search")
    boundary()
    audit = {}
    report = decode(frames, audit=audit)
    boundary()
    verdict = {
        "trial": i,
        "challenge": session,
        "bits": report["bits"],
        "status": report["status"],
        "crc": report["checks"]["crc12"],
        "attempts": report["checks"]["attempts"],
        "assignments": report["checks"]["assignments"],
        "solo": sum(r["solo"] for r in report["stations"]),
        "veto": bool(
            any(audit["solo_words"])
            or any(audit["solo_converged"])
            or any(report["bits"] in labels for labels in audit["solo_lists"])
        ),
    }
    return verdict


def solve(folder, out):
    require(not out.exists(), "submission already exists")
    require(
        "blind.make" not in sys.modules and "blind.grade" not in sys.modules,
        "evaluator imported by solver",
    )
    plan = manifest(folder)
    session = checksum(plan)
    work = out.parent / (".checkpoint-" + session)
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    rows = []
    for i, hashes in enumerate(plan["files"]):
        path = work / f"{i:05d}.json"
        if not path.exists():
            verdict = decision(folder, session, i, hashes)
            save(path, signed(verdict))
        row = unpack(load(path))
        require(row["challenge"] == session and row["trial"] == i, "different checkpoint")
        rows.append(row)
        print("Sealed", len(rows), "of", len(plan["files"]), flush=True)
    save(out, signed({"challenge": session, "rows": rows}))
    require(unpack(load(out))["rows"] == rows, "submission readback failed")
    print("Return this complete submission to the evaluator", out)


def recheck(folder, submitted):
    """Cold replay. Never reuse a submission's cached decisions or load truth."""
    require(
        "blind.make" not in sys.modules and "blind.grade" not in sys.modules,
        "evaluator imported by auditor",
    )
    plan = manifest(folder)
    session = checksum(plan)
    row = unpack(load(submitted))
    require(
        session == row["challenge"] and len(row["rows"]) == len(plan["files"]),
        "wrong challenge or incomplete submission",
    )
    mismatches = []
    for j, hashes in enumerate(plan["files"]):
        actual = decision(folder, session, j, hashes)
        if checksum(actual) != checksum(row["rows"][j]):
            mismatches.append(j)
        print("Recomputed", j + 1, "of", len(plan["files"]), flush=True)
    require(not mismatches, "decision or work count differs in cases " + str(mismatches))
    print("Verified submission", checksum(row))
