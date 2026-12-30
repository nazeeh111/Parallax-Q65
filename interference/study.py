"""A new, sealed measurement following the failure on continuous carriers."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from concurrent.futures import FIRST_COMPLETED, wait
from pathlib import Path

from field.validate import verify as parent
from parallax import fec
from parallax.catalog import IQ, ROOT, digest
from parallax.freeze import canonical, utc, write
from parallax.study import environment, pool

from .bands import OFFSETS, prepare
from .scene import cases, expected, make
from .worker import hub_task, station_task

PIN = ROOT / "protocol/interference.json"
ORIGINAL = ROOT / "work/interference-run"
REPLICA = ROOT / "work/interference-replica"


def identity(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def inputs():
    names = ["interference-study", "linecheck.py", "protocol/interference.md"]
    names.extend(
        "interference/" + part + ".py"
        for part in ("__init__", "bands", "filter", "order", "scene", "study", "worker")
    )
    return {**{p: digest(ROOT / p) for p in names}, "inherited": parent()["id"]}


def verify():
    info = json.loads(PIN.read_bytes())
    if info["inputs"] != inputs() or identity(info["inputs"]) != info["id"]:
        raise RuntimeError("interference protocol, dependency or source changed")
    return info


def freeze():
    if PIN.exists() or ORIGINAL.exists():
        raise ValueError("study already initialized")
    snapshot = inputs()
    seed = os.urandom(32)
    ORIGINAL.mkdir(mode=0o700, parents=True)
    with (ORIGINAL / "secret").open("xb") as f:
        f.write(seed)
        f.flush()
        os.fsync(f.fileno())
    with PIN.open("xb") as f:
        f.write(
            canonical(
                {
                    "id": identity(snapshot),
                    "inputs": snapshot,
                    "seed_sha256": hashlib.sha256(seed).hexdigest(),
                    "utc": utc(),
                }
            )
        )
        f.flush()
        os.fsync(f.fileno())
    print("Receiver committed", verify()["id"], flush=True)


def key(kind, j):
    return f"{kind}-{j:03d}"


def read(file, lock):
    data = json.loads(file.read_bytes())
    h = data.pop("hash")
    if (
        data["case"] != file.stem
        or data["lock"] != lock["id"]
        or data["nonce"] != lock["seed_sha256"]
        or identity(data) != h
        or set(data["answers"]) != {"maps", "phase", "filtered_maps", "filtered_phase"}
    ):
        raise ValueError("invalid record")
    data["hash"] = h
    return data


def run(root, seed, lock, jobs):
    schedule = []
    done = 0
    for kind, j in cases():
        path = root / "cases" / (key(kind, j) + ".json")
        if path.exists():
            read(path, lock)
            done += 1
        else:
            schedule.append((path, kind, j))
    total = done + len(schedule)
    print(utc(), "verified", done, "pending", len(schedule), flush=True)
    if not schedule:
        return
    queue = iter(schedule)
    n = max(1, jobs // 3)
    pending = {}
    active = {}
    with pool(n) as stations, pool(jobs - n) as hubs:
        while True:
            while len(active) < jobs + 2:
                item = next(queue, None)
                if item is None:
                    break
                path, kind, j = item
                active[path] = {
                    "case": path.stem,
                    "nonce": lock["seed_sha256"],
                    "lock": lock["id"],
                    "answers": {},
                    "hub_s": 0.0,
                    "wire": {},
                }
                pending[stations.submit(station_task, make(seed, kind, j))] = (path, ())
            if not pending:
                break
            for fut in wait(pending, return_when=FIRST_COMPLETED).done:
                path, labels = pending.pop(fut)
                entry = active[path]
                if not labels:
                    base, filtered, removed, seconds = fut.result()
                    entry["projected"] = removed
                    entry["stations_s"] = seconds
                    batches = {}
                    for packets, label in zip(
                        (*base, *filtered),
                        ("phase", "maps", "filtered_phase", "filtered_maps"),
                        strict=True,
                    ):
                        # Reuse an exact packet set only if all transmitted bytes
                        # agree. Different encodings are separate invocations.
                        batches.setdefault(packets, []).append(label)
                        entry["wire"][label] = hashlib.sha256(b"".join(packets)).hexdigest()
                    for packets, labels_ in batches.items():
                        pending[hubs.submit(hub_task, packets)] = (path, tuple(labels_))
                else:
                    answer, seconds = fut.result()
                    entry["hub_s"] += seconds
                    for label in labels:
                        entry["answers"][label] = answer
                    if len(entry["answers"]) == 4:
                        entry.update(completed=utc(), hub_s=round(entry["hub_s"], 5))
                        entry["hash"] = identity(entry)
                        if path.exists():
                            raise FileExistsError("unexpected writer")
                        write(path, entry)
                        read(path, lock)
                        del active[path]
                        done += 1
                        if done == 1 or done % 10 == 0 or done == total:
                            print(utc(), done, "/", total, flush=True)
    if done != total or active:
        raise ValueError("incomplete queue")


def seal(root, lock):
    if verify() != lock:
        raise ValueError("lock changed")
    hashes = {
        key(k, i): read(root / "cases" / (key(k, i) + ".json"), lock)["hash"]
        for k, i in cases()
    }
    code = identity(hashes)
    if len(hashes) != 720:
        raise ValueError("missing trial")
    path = root / "sealed.json"
    if not path.exists():
        write(path, {"root": code, "time": utc(), "records": hashes})
    sealed = json.loads(path.read_bytes())
    if sealed["root"] != code or hashes != sealed["records"]:
        raise ValueError("seal mismatch")
    return sealed


def grade(root, seed, lock, sealed):
    from analysis.certificates import measured

    rows = io.StringIO()
    table = None
    for kind, j in cases():
        name = key(kind, j)
        d = read(root / "cases" / (name + ".json"), lock)
        if sealed["records"][name] != d["hash"]:
            raise ValueError("changed record")
        truth = expected(seed, kind, j)
        for label in ("phase", "maps", "filtered_phase", "filtered_maps"):
            ans = d["answers"][label]
            initial = ans["candidate"]
            gate = ans["test"]
            passed = bool(gate and gate["passed"])
            if ans["accepted"] != (initial if passed else None):
                raise ValueError("inconsistent veto")
            receipt = ""
            if initial:
                if (
                    list(fec.crc(fec.unpack(initial))) != ans["crc"]
                    or not (fec.reference(initial) == fec.encode(initial)).all()
                ):
                    raise ValueError("invalid checksum or parity")
                if truth is not None:
                    receipt = measured(initial, ans["crc"])
            row = {
                "case": name,
                "kind": kind,
                "pair": j,
                "band_hz": int(OFFSETS[j]),
                "method": label,
                "bytes": 57344,
                "removed": d["projected"] if label.startswith("filtered") else 0,
                "initial": int(bool(initial)),
                "initial_exact": int(initial is not None and initial == truth),
                "agreement": None if not gate else gate["agreement"],
                "support": None if not gate else gate["support"],
                "released": int(passed),
                "exact": int(passed and initial == truth),
                "incorrect": int(passed and initial != truth),
                "calls": ans["attempts"],
                "assignments": ans["assignments"],
                "word_receipt": receipt,
                "transfer_receipt": d["wire"][label],
            }
            if table is None:
                table = csv.DictWriter(rows, fieldnames=row, lineterminator="\n")
                table.writeheader()
            table.writerow(row)
    out = root / "export"
    out.mkdir(exist_ok=True)
    csv_path = out / "interference.csv"
    temp = csv_path.with_suffix(".partial")
    temp.write_bytes(rows.getvalue().encode("ascii"))
    temp.replace(csv_path)
    write(
        out / "interference-reveal.json",
        {
            "id": lock["id"],
            "root": sealed["root"],
            "seed": seed.hex(),
            "csv": digest(csv_path),
            "sealed_utc": sealed["time"],
            "records": len(sealed["records"]),
            "runtime": environment(),
        },
    )
    print(utc(), "graded", len(sealed["records"]), "interference cases", flush=True)


def trial(jobs, iq=IQ, original=False):
    if not 2 <= jobs <= 16:
        raise ValueError("expected 2 through 16 workers")
    lock = verify()
    root = ORIGINAL if original else REPLICA
    if original:
        seed = (root / "secret").read_bytes()
    else:
        seed = bytes.fromhex(
            json.loads((ROOT / "results/interference-reveal.json").read_bytes())["seed"]
        )
    if len(seed) != 32 or hashlib.sha256(seed).hexdigest() != lock["seed_sha256"]:
        raise ValueError("incorrect seed")
    root.mkdir(exist_ok=True, parents=True)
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
    a = ap.parse_args()
    if a.verify:
        print("Interference filter", verify()["id"])
    else:
        trial(a.jobs, a.iq)
