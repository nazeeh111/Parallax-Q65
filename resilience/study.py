"""A separate receiver lock, pre-echo inputs and complete trial records."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import random
from concurrent.futures import FIRST_COMPLETED, wait
from pathlib import Path

from interference.study import identity, key
from interference.study import verify as parent
from parallax import fec
from parallax.catalog import EPOCHS, IQ, ROOT, digest
from parallax.freeze import canonical, utc, write
from parallax.study import environment, pool

from .bank import OFFSETS, prepare
from .scene import cases, expected, make
from .worker import hub, stations

PIN = ROOT / "protocol/diversity.json"
ORIGINAL = ROOT / "work/diversity-run"
REPLICA = ROOT / "work/diversity-replica"
ARMS = ("phase", "maps", "notched_phase", "notched_maps")


def inputs():
    paths = [
        "protocol/diversity.md",
        "diversity-study",
        "diversityrun.py",
        "field/receiver.py",
        "analysis/certificates.py",
    ]
    paths += [
        "resilience/" + s + ".py"
        for s in ("__init__", "bank", "evidence", "notch", "scene", "study", "worker")
    ]
    return {**{p: digest(ROOT / p) for p in paths}, "inherited": parent()["id"]}


def verify():
    data = json.loads(PIN.read_bytes())
    if inputs() != data["inputs"] or identity(data["inputs"]) != data["id"]:
        raise ValueError("frequency diversity source or parent changed")
    return data


def freeze():
    if PIN.exists() or ORIGINAL.exists():
        raise ValueError("study already initialized")
    snapshot = inputs()
    nonce = os.urandom(32)
    ORIGINAL.mkdir(parents=True, mode=0o700)
    for dest, blob in [
        (ORIGINAL / "secret", nonce),
        (
            PIN,
            canonical(
                {
                    "inputs": snapshot,
                    "id": identity(snapshot),
                    "seed_sha256": hashlib.sha256(nonce).hexdigest(),
                    "utc": utc(),
                }
            ),
        ),
    ]:
        with dest.open("xb") as stream:
            stream.write(blob)
            stream.flush()
            os.fsync(stream.fileno())
    print("Committed", verify()["id"], flush=True)


def read(path, lock):
    record = json.loads(path.read_bytes())
    check = record.pop("hash")
    if (
        record["case"] != path.stem
        or record["lock"] != lock["id"]
        or record["nonce"] != lock["seed_sha256"]
        or set(record["answers"]) != set(ARMS)
        or set(record["wire"]) != set(ARMS)
        or identity(record) != check
        or len(record["raw"]) != (7 if int(path.stem.split("-")[1]) < 64 else 0)
    ):
        raise ValueError("inconsistent test record")
    record["hash"] = check
    return record


def run(root, seed, lock, jobs):
    schedule = cases()
    random.Random(302991).shuffle(schedule)
    todo = []
    for kind, j in schedule:
        path = root / "cases" / (key(kind, j) + ".json")
        if path.exists():
            read(path, lock)
        else:
            todo.append((path, kind, j))
    total = len(schedule)
    done = total - len(todo)
    print(utc(), "verified", done, "pending", len(todo), flush=True)
    if not todo:
        return
    if (root / "sealed.json").exists():
        raise ValueError("missing record from a sealed trial")
    queue = iter(todo)
    pending = {}
    active = {}
    station_jobs = max(1, round(0.40 * jobs))
    with pool(station_jobs) as local, pool(jobs - station_jobs) as network:
        while True:
            while len(active) < jobs + 3:
                item = next(queue, None)
                if item is None:
                    break
                path, kind, j = item
                entry = {
                    "case": path.stem,
                    "lock": lock["id"],
                    "nonce": lock["seed_sha256"],
                    "answers": {},
                    "wire": {},
                }
                active[path] = entry
                future = local.submit(stations, make(seed, kind, j), j < 64)
                pending[future] = (path, ())
            if not pending:
                break
            for finished in wait(pending, return_when=FIRST_COMPLETED).done:
                path, names = pending.pop(finished)
                item = active[path]
                if not names:
                    versions, comparison = finished.result()
                    item.update(comparison)
                    groups = {}
                    for k, packets in zip(ARMS, versions, strict=True):
                        item["wire"][k] = hashlib.sha256(b"".join(packets)).hexdigest()
                        groups.setdefault(packets, []).append(k)
                    for packets, arms in groups.items():
                        pending[network.submit(hub, packets)] = (path, arms)
                else:
                    answer = finished.result()
                    for name in names:
                        item["answers"][name] = answer
                    if len(item["answers"]) == len(ARMS):
                        item["completed"] = utc()
                        item["hash"] = identity(item)
                        if path.exists():
                            raise ValueError("unexpected writer")
                        write(path, item)
                        read(path, lock)
                        del active[path]
                        done += 1
                        if done == 1 or done % 10 == 0 or done == total:
                            print(utc(), done, "/", total, flush=True)
    if done != total or active:
        raise ValueError("incomplete trial")


def seal(root, lock):
    if verify() != lock:
        raise ValueError("source changed while running")
    hashes = {
        key(k, j): read(root / "cases" / (key(k, j) + ".json"), lock)["hash"]
        for k, j in cases()
    }
    if len(hashes) != 950:
        raise ValueError("incomplete trial records")
    out = root / "sealed.json"
    if not out.exists():
        write(out, {"root": identity(hashes), "time": utc(), "records": hashes})
    s = json.loads(out.read_bytes())
    if s["records"] != hashes or s["root"] != identity(hashes):
        raise ValueError("invalid seal")
    return s


def flags(rows, truth):
    return [int(any(r[k] for r in rows)) for k in ("accepted", "converged")] + [
        int(any(truth in r["listed"] for r in rows))
    ]


def grade(root, seed, lock, sealed):
    from analysis.certificates import measured

    output = io.StringIO()
    table = None
    for kind, j in cases():
        name = key(kind, j)
        record = read(root / "cases" / (name + ".json"), lock)
        if record["hash"] != sealed["records"][name]:
            raise ValueError("changed trial")
        truth = expected(seed, kind, j)
        raw = record["raw"]
        a, b, c = flags(raw, truth)
        packet = [x["solo"] for x in record["answers"].values()]
        veto = bool(a or b or c or any(flags(packet, truth)))
        for method in ARMS:
            data = record["answers"][method]
            w = data["before"]
            gate = data["diversity"]
            if (
                bool(gate) != bool(w)
                or (w if gate and gate["passed"] else None) != data["after"]
            ):
                raise ValueError("unexpected replacement word")
            receipt = ""
            if w:
                if (
                    data["crc"] != list(fec.crc(fec.unpack(w)))
                    or not (fec.encode(w) == fec.reference(w)).all()
                ):
                    raise ValueError("incorrect reconstruction")
                if truth:
                    receipt = measured(w, data["crc"])
            x, y, z = flags([data["solo"]], truth)
            release = data["after"] is not None
            exact = release and w == truth
            row = {
                "case": name,
                "kind": kind,
                "pair": j,
                "epoch": EPOCHS[j % 2],
                "band_hz": int(OFFSETS[j]),
                "method": method,
                "bytes": 57344,
                "coherent": record["coherent"],
                "notches": record["notches"] if method.startswith("notched") else 0,
                "candidate": int(w is not None),
                "candidate_exact": int(w is not None and w == truth),
                "agreement": gate["agreement"] if gate else None,
                "support": gate["support"] if gate else None,
                "radius": gate["radius"] if gate else None,
                "released": int(release),
                "exact": int(exact),
                "incorrect": int(release and not exact),
                "strict": int(exact and len(raw) == 7 and not veto),
                "raw_comparisons": len(raw),
                "raw_solo": a,
                "raw_converged": b,
                "raw_listed": c,
                "packet_solo": x,
                "packet_converged": y,
                "packet_listed": z,
                "veto": int(veto),
                "calls": data["calls"],
                "assignments": data["assignments"],
                "map_solo_calls": data["solo"].get("calls", 0),
                "map_solo_assignments": data["solo"].get("assignments", 0),
                "raw_calls": sum(r["calls"] for r in raw),
                "raw_assignments": sum(r["assignments"] for r in raw),
                "word_receipt": receipt,
                "transfer_receipt": record["wire"][method],
            }
            if table is None:
                table = csv.DictWriter(output, fieldnames=row, lineterminator="\n")
                table.writeheader()
            table.writerow(row)
    out = root / "export"
    out.mkdir(exist_ok=True)
    dest = out / "diversity.csv"
    temp = dest.with_suffix(".partial")
    temp.write_bytes(output.getvalue().encode("ascii"))
    temp.replace(dest)
    write(
        out / "diversity-reveal.json",
        {
            "id": lock["id"],
            "records": len(sealed["records"]),
            "root": sealed["root"],
            "sealed_utc": sealed["time"],
            "csv": digest(dest),
            "seed": seed.hex(),
            "runtime": environment(),
        },
    )
    print(utc(), "graded", len(sealed["records"]), "frequency diversity cases", flush=True)


def trial(jobs, iq=IQ, original=False):
    if not 2 <= jobs <= 16:
        raise ValueError("use 2 through 16 workers")
    lock = verify()
    root = ORIGINAL if original else REPLICA
    seed = (
        (root / "secret").read_bytes()
        if original
        else bytes.fromhex(
            json.loads((ROOT / "results/diversity-reveal.json").read_bytes())["seed"]
        )
    )
    if hashlib.sha256(seed).hexdigest() != lock["seed_sha256"]:
        raise ValueError("different test seed")
    root.mkdir(parents=True, exist_ok=True)
    stamp = root / "environment.json"
    if stamp.exists() and json.loads(stamp.read_bytes()) != environment():
        raise ValueError("runtime changed")
    if not stamp.exists():
        write(stamp, environment())
    prepare(iq)
    run(root, seed, lock, jobs)
    sealed = seal(root, lock)
    print("Sealed", sealed["time"], flush=True)
    grade(root, seed, lock, sealed)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--iq", type=Path, default=IQ)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        print("Frequency diversity", verify()["id"])
    else:
        trial(args.jobs, args.iq)
