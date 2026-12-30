"""A second local commitment, exclusively on disjoint off-channel slices.

No receiver changes, additional search, or additional scoring of the archive
are permitted by this module. The worker and scoring APIs are separate.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from concurrent.futures import FIRST_COMPLETED, wait

import numpy as np

from parallax.catalog import IQ, ROOT, digest
from parallax.freeze import canonical, check, utc, write
from parallax.study import environment, pool

from .corpus import OFFSETS, prepare
from .scenes import LEVELS, cases, expected, generate, identity
from .score import hub, stations

PROTOCOL = ROOT / "protocol/field.json"
ORIGINAL = ROOT / "work/discovery"
REPLICA = ROOT / "work/field-replica"
FIELDS = ("first", "local", "guided", "shared", "lattice")


def signature():
    inputs = ["field-study", "fieldrun.py", "protocol/field.md"]
    inputs.extend(
        "field/" + s + ".py"
        for s in (
            "__init__",
            "packet",
            "radio",
            "lattice",
            "array",
            "score",
            "validate",
            "corpus",
            "scenes",
            "sigmf",
        )
    )
    spec = {k: digest(ROOT / k) for k in inputs}
    spec["inherited"] = check()["id"]
    return hashlib.sha256(canonical(spec)).hexdigest(), spec


def freeze():
    """One local precommitment, before field scoring. Never replace an existing one."""
    code, spec = signature()
    if PROTOCOL.exists() or ORIGINAL.exists():
        raise FileExistsError("field study already created")
    ORIGINAL.mkdir(mode=0o700, parents=True)
    seed = os.urandom(32)
    with (ORIGINAL / "secret").open("xb") as f:
        f.write(seed)
        f.flush()
        os.fsync(f.fileno())
    stamp = {
        "id": code,
        "inputs": spec,
        "utc": utc(),
        "seed_sha256": hashlib.sha256(seed).hexdigest(),
    }
    with PROTOCOL.open("xb") as f:
        f.write(canonical(stamp))
        f.flush()
        os.fsync(f.fileno())
    verify()
    print("Committed", code, stamp["utc"], flush=True)


def verify():
    stamp = json.loads(PROTOCOL.read_bytes())
    code, spec = signature()
    if spec != stamp["inputs"] or code != stamp["id"]:
        raise ValueError("field receiver, generator or specification changed")
    return stamp


def confirm_seed(secret, stamp):
    if len(secret) != 32 or hashlib.sha256(secret).hexdigest() != stamp["seed_sha256"]:
        raise ValueError("test seed commitment differs")


def read_record(path, stamp):
    row = json.loads(path.read_bytes())
    h = row.pop("sha256")
    if (
        hashlib.sha256(canonical(row)).hexdigest() != h
        or row["id"] != stamp["id"]
        or row["nonce"] != stamp["seed_sha256"]
        or row["case"] != path.stem
    ):
        raise ValueError("case content, label or source mismatch")
    if row["result"]["checks"]["bytes"] != 7 * 8192 or len(row["result"]["stations"]) != 7:
        raise ValueError("incorrect transfer or receiver count")
    row["sha256"] = h
    return row


def evaluate(root, stamp, seed, jobs):
    work = []
    base = root / "cases"
    for kind, j in cases():
        path = base / (identity(kind, j) + ".json")
        if path.exists():
            read_record(path, stamp)
        else:
            work.append((kind, j, path))
    count = sum(1 for _ in cases())
    done = count - len(work)
    print(utc(), "verified", done, "pending", len(work), flush=True)
    if not work:
        return
    nlocal = max(1, (jobs + 1) // 3)
    pending = {}
    task = iter(work)
    # A fresh spawn context for each role. Neither worker pool receives
    # the truth, generator state or a case label. Only the sender sees IQ.
    with pool(nlocal) as sender, pool(jobs - nlocal) as decoder:
        while True:
            while len(pending) < 2 * jobs:
                item = next(task, None)
                if item is None:
                    break
                kind, j, path = item
                inputs, _ = generate(seed, kind, j)
                pending[sender.submit(stations, inputs)] = (path, None)
            if not pending:
                break
            for future in wait(pending, return_when=FIRST_COMPLETED).done:
                path, first = pending.pop(future)
                if first is None:
                    packets, raw, cost = future.result()
                    pending[decoder.submit(hub, packets)] = (path, (raw, cost))
                else:
                    raw, cost = first
                    result, audit, report_hash, hub_cost = future.result()
                    record = {
                        "id": stamp["id"],
                        "nonce": stamp["seed_sha256"],
                        "case": path.stem,
                        "completed": utc(),
                        "result": result,
                        "audit": audit,
                        "raw": raw,
                        "packet_digest": report_hash,
                        "seconds": [cost, hub_cost],
                    }
                    record["sha256"] = hashlib.sha256(canonical(record)).hexdigest()
                    if path.exists():
                        raise FileExistsError("concurrent writer")
                    write(path, record)
                    read_record(path, stamp)
                    done += 1
                    if done % 10 == 0 or done == 1 or done == count:
                        print(utc(), done, "/", count, flush=True)


def seal(root, stamp):
    table = {}
    for kind, j in cases():
        name = identity(kind, j)
        table[name] = read_record(root / "cases" / (name + ".json"), stamp)["sha256"]
    if len(table) != sum(1 for _ in cases()) or verify() != stamp:
        raise ValueError("incomplete field study")
    value = hashlib.sha256(canonical(table)).hexdigest()
    path = root / "sealed.json"
    if not path.exists():
        write(path, {"root": value, "time": utc(), "records": table})
    record = json.loads(path.read_bytes())
    if record["root"] != value or record["records"] != table:
        raise ValueError("sealed records changed")
    return record


def near(truth, points):
    # A descriptive tolerance, more generous than one grid step. This is
    # calculated only after the last search is sealed.
    dt, hz = truth
    return any(abs(t - dt) <= 1 / 3 and abs(f - hz) <= 0.6 for t, f in points)


def grade(record, kind, j, seed):
    result, ctx, raw = record["result"], record["audit"], record["raw"]
    truth = expected(seed, kind, j)
    word = result["bits"]
    if bool(word) != bool(result["checks"]["reencoded"]) or (
        word and result["status"] != "recovered"
    ):
        raise ValueError("inconsistent verdict")
    exact = word is not None and word == truth
    info = {
        "case": identity(kind, j),
        "kind": kind,
        "pair": j,
        "band_hz": int(OFFSETS[j]),
        "nominal_db": LEVELS[kind],
        "verdict": result["status"],
        "released": int(bool(word)),
        "exact": int(exact),
        "incorrect": int(bool(word) and not exact),
    }
    for name in FIELDS:
        info[name + "_release"] = int(bool(ctx[name]))
        info[name + "_exact"] = int(ctx[name] is not None and ctx[name] == truth)
    for name, data in [("packet", ctx), ("raw", raw)]:
        info[name + "_solo"] = sum(bool(w) for w in data["solo_words"])
        info[name + "_solo_exact"] = sum(bool(w) and w == truth for w in data["solo_words"])
        info[name + "_converged"] = sum(bool(items) for items in data["solo_converged"])
        info[name + "_listed"] = sum(truth in items for items in data["solo_lists"])
    no_solo = not any(
        info[name + "_" + kind_]
        for name in ("packet", "raw")
        for kind_ in ("solo", "converged", "listed")
    )
    info["strict_network_only"] = int(exact and no_solo)
    info["omit_same"] = sum(r.get("omitted_same", False) for r in result["stations"])
    info["selected_outside"] = sum(
        r.get("selected_outside_menu", False) for r in result["stations"]
    )
    info["first_near"] = info["hints_near"] = info["menu_near"] = info["selected_near"] = None
    if truth is not None:
        _, track = generate(seed, kind, j)
        hints = ctx["hints"]
        for name, choices in [
            ("first", [[a[0]] for a in hints]),
            ("hints", hints),
            ("menu", ctx["local_menus"]),
        ]:
            info[name + "_near"] = sum(near(v, o) for v, o in zip(track, choices, strict=True))
        if word:
            info["selected_near"] = sum(
                near(v, [(r["selected"]["offset_s"], r["selected"]["frequency_hz"])])
                for v, r in zip(track, result["stations"], strict=True)
            )
    info["points"] = result["score"]
    info["margin"] = result["margin"]
    info["bytes"] = result["checks"]["bytes"]
    info["assignments"] = result["checks"]["assignments"]
    info["attempts"] = result["checks"]["attempts"]
    info["unique"] = result["checks"]["unique_verified_proposals"]
    info["raw_attempts"] = raw["bp"]
    info["raw_assignments"] = raw["assignments"]
    info["packet_digest"] = record["packet_digest"]
    return info


def publish(root, seed):
    stamp = verify()
    confirm_seed(seed, stamp)
    lock = seal(root, stamp)
    result = root / "export"
    result.mkdir(exist_ok=True)
    csvtext = io.StringIO()
    writer = None
    costs = []
    for kind, j in cases():
        name = identity(kind, j)
        row = read_record(root / "cases" / (name + ".json"), stamp)
        if row["sha256"] != lock["records"][name]:
            raise ValueError("changed record")
        costs.append(row["seconds"])
        data = grade(row, kind, j, seed)
        if writer is None:
            writer = csv.DictWriter(csvtext, fieldnames=list(data), lineterminator="\n")
            writer.writeheader()
        writer.writerow(data)
    output = result / "field.csv"
    tmp = output.with_suffix(".partial")
    tmp.write_bytes(csvtext.getvalue().encode("ascii"))
    tmp.replace(output)
    write(
        result / "field-reveal.json",
        {
            "id": stamp["id"],
            "root": lock["root"],
            "sealed_utc": lock["time"],
            "records": len(costs),
            "seed": seed.hex(),
            "csv": digest(output),
            "runtime": environment(),
            "median_cpu_s": np.median(costs, axis=0).tolist(),
        },
    )
    print(utc(), "graded", len(costs), "records", flush=True)


def run(jobs, original=False, iq=IQ):
    if not 2 <= jobs <= 16:
        raise ValueError("use 2–16 workers across the two roles")
    stamp = verify()
    root = ORIGINAL if original else REPLICA
    if original:
        seed = (root / "secret").read_bytes()
    else:
        data = json.loads((ROOT / "results/field-reveal.json").read_bytes())
        seed = bytes.fromhex(data["seed"])
    confirm_seed(seed, stamp)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "environment.json"
    if path.exists() and json.loads(path.read_bytes()) != environment():
        raise ValueError("environment changed")
    if not path.exists():
        write(path, environment())
    prepare(iq)
    evaluate(root, stamp, seed, jobs)
    publish(root, seed)


def main():
    from pathlib import Path

    ap = argparse.ArgumentParser(
        description="Reproduce the supplemental blind tests on disjoint frequency slices."
    )
    ap.add_argument("--jobs", type=int, default=3, help="total number of local and hub workers")
    ap.add_argument("--iq", type=Path, default=IQ, help="directory of the checked SigMF pairs")
    ap.add_argument("--verify", action="store_true", help="check receiver snapshot only")
    a = ap.parse_args()
    if a.verify:
        print("Field receiver", verify()["id"])
    else:
        run(a.jobs, iq=a.iq)
