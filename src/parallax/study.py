"""Reproducible blind-trial harness. Contains no decoding rules."""

from __future__ import annotations

import hashlib
import json
import multiprocessing
import platform
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait

import numpy as np
import scipy

from .catalog import ROOT, SITES, digest
from .challenge import prepare_case
from .corpus import prepare
from .freeze import canonical, check, utc, write
from .protocol import TRIALS, Case, cases, families
from .worker import evaluate

ALL = ("cal", "archive", "off", "uncoded", "line", "inject")
DEFAULT = ROOT / "work/study"


def commitment():
    return json.loads((ROOT / "protocol/commitment.json").read_text())


def keyfile(destination, lock, replica=False):
    expected = commitment()
    if replica:
        secret = bytes.fromhex(json.loads((ROOT / "results/reveal.json").read_text())["seed"])
    else:
        secret = (destination / "secret").read_bytes()
    if (
        len(secret) != 32
        or hashlib.sha256(secret).hexdigest() != expected["sha256"]
        or lock["id"] != expected["receiver"]
    ):
        raise RuntimeError("challenge commitment mismatch")
    return secret


def remap(values, order):
    """Recover attribution *after* anonymous decoding, preserving contribution order."""
    output = {}
    for key, value in values.items():
        group, method = key.split("/")
        for prefix in ("solo", "average"):
            if method.startswith(prefix):
                method = prefix + "-" + order[int(method[len(prefix) :])]
        output[group + "/" + method] = value
    if set(output) != set(families()):
        raise RuntimeError("missing estimator")
    return output


def filename(root, case):
    return root / "cases" / case.kind / (case.key + ".json")


def validate(obs, case, pin):
    if (
        obs["case"] != case.key
        or obs["receiver"] != pin
        or obs["commitment"] != commitment()["sha256"]
    ):
        raise ValueError("case, build or seed mismatch")
    if set(obs["scores"]) != set(families()) or sorted(obs["order"]) != sorted(SITES):
        raise ValueError("incomplete record")
    if len(obs["stations"]) != 2 or any(len(row) != len(SITES) for row in obs["stations"]):
        raise ValueError("incomplete stations")
    expected = obs["record_sha256"]
    actual = hashlib.sha256(
        canonical({k: v for k, v in obs.items() if k != "record_sha256"})
    ).hexdigest()
    if actual != expected:
        raise ValueError("record changed after execution")
    return obs


def load(root, case, pin):
    return validate(json.loads(filename(root, case).read_bytes()), case, pin)


def score_record(case, pin, order, result):
    scores, details, cpu = result
    data = {
        "receiver": pin,
        "commitment": commitment()["sha256"],
        "case": case.key,
        "order": order,
        "scores": remap(scores, order),
        "stations": details,
        "cpu_s": cpu,
        "completed": utc(),
    }
    data["record_sha256"] = hashlib.sha256(canonical(data)).hexdigest()
    return validate(data, case, pin)


def pool(njobs):
    if not 1 <= njobs <= 32:
        raise ValueError("jobs out of range")
    return ProcessPoolExecutor(
        max_workers=njobs, mp_context=multiprocessing.get_context("spawn")
    )


def evaluate_set(root, group, pin, secret, executor, jobs):
    """Revalidate the last durable effect before scheduling any retry."""
    work = []
    already = 0
    t = time.monotonic()
    for case in cases(group):
        if filename(root, case).exists():
            load(root, case, pin)
            already += 1
        else:
            work.append(case)
    print(utc(), group, "validated", already, "pending", len(work), flush=True)
    it = iter(work)
    active = {}
    completed = 0
    while True:
        while len(active) < jobs + 1:
            case = next(it, None)
            if case is None:
                break
            data, order, _ = prepare_case(secret, case)
            # Only the numerical arrays and one omission index cross the boundary.
            future = executor.submit(evaluate, data, order.index("lovell"))
            active[future] = (case, order)
        if not active:
            break
        for fut in wait(active, return_when=FIRST_COMPLETED).done:
            case, order = active.pop(fut)
            data = score_record(case, pin, order, fut.result())
            dest = filename(root, case)
            if dest.exists():
                raise RuntimeError("a second writer is running")
            write(dest, data)
            load(root, case, pin)
            completed += 1
            if completed == 1 or completed % 10 == 0 or completed == len(work):
                print(
                    utc(),
                    group,
                    completed + already,
                    "/",
                    len(work) + already,
                    "wall seconds per new case",
                    round((time.monotonic() - t) / completed, 3),
                    flush=True,
                )


def environment():
    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "os": platform.system(),
        "arch": platform.machine(),
        "native": digest(ROOT / "build/libq65.so"),
    }


def run(root, iq, jobs, replica=False):
    pin = check()["id"]
    secret = keyfile(root, {"id": pin}, replica)
    root.mkdir(exist_ok=True, parents=True)
    env = environment()
    stamp = root / "runtime.json"
    if stamp.exists() and json.loads(stamp.read_bytes()) != env:
        raise RuntimeError("runtime changed since checkpoint, use a clean study directory")
    if not stamp.exists():
        write(stamp, env)
    prepare("off", iq)
    with pool(jobs) as executor:
        for group in ALL:
            if group == "archive":
                # Record cuts before the carrier is even channelized.
                from .decisions import archive, calibration

                cut = calibration(root, pin)
                write(root / "calibration.json", cut)
                prepare("echo", iq)
            evaluate_set(root, group, pin, secret, executor, jobs)
            if group == "archive":
                write(root / "archive.json", archive(root, pin, cut))
                print("Independent archive decisions saved", utc(), flush=True)
    if check()["id"] != pin:
        raise RuntimeError("source changed while running")
    # Commit to case files before revealing any challenge label.
    hashes = {c.key: load(root, c, pin)["record_sha256"] for g in ALL for c in cases(g)}
    if len(hashes) != TRIALS + 1:
        raise ValueError("incomplete study")
    write(
        root / "sealed.json",
        {
            "receiver": pin,
            "time": utc(),
            "records": hashes,
            "root": hashlib.sha256(canonical(hashes)).hexdigest(),
        },
    )
    print("All cases complete", len(hashes), utc(), flush=True)


def replay_single(root, iq):
    """Normal replay uses frozen calibrated cuts; it never loads the reveal seed."""
    from .decisions import archive

    pin = check()["id"]
    cut = json.loads((ROOT / "results/calibration.json").read_bytes())
    if cut["receiver"] != pin:
        raise ValueError("foreign calibration")
    prepare("echo", iq)
    case = Case("archive", 0)
    data, order, _ = prepare_case(b"", case)
    with pool(1) as executor:
        rec = score_record(
            case, pin, order, executor.submit(evaluate, data, order.index("lovell")).result()
        )
    write(filename(root, case), rec)
    result = archive(root, pin, cut)
    write(root / "archive.json", result)
    return result
