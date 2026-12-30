"""Separated station and hub process entry points. Outcomes contain no truth."""

from __future__ import annotations

import sys
import time
from dataclasses import replace

from field.array import join
from field.packet import send
from field.score import boundary
from parallax.station import analyze, expanded
from parallax.wire import pack

from .filter import suppress
from .order import maps, protect


def blind():
    boundary()
    if any(
        k in sys.modules
        for k in ("interference.study", "interference.scene", "interference.bands")
    ):
        raise RuntimeError("evaluator reached a worker")


def packages(x):
    clean, receipt = suppress(x)

    def frames(b):
        report = replace(expanded(analyze(b)), tag=x.tag)
        return (send(b, source=x.tag), pack(report, 4, 4))

    legacy = frames(x)
    return legacy, (frames(clean) if receipt else legacy), receipt is not None


def station_task(blocks):
    blind()
    start = time.process_time()
    answer = [packages(x) for x in blocks]
    raw, guard, removed = zip(*answer, strict=True)
    blind()
    return (
        tuple(zip(*raw, strict=True)),
        tuple(zip(*guard, strict=True)),
        sum(removed),
        round(time.process_time() - start, 5),
    )


def evaluate(packets):
    if len(packets) != 7 or not all(isinstance(p, bytes) and len(p) == 8192 for p in packets):
        raise ValueError("invalid hub transfer")
    if packets[0][:4] == b"PHQ1":
        initial = join(packets)
        final = protect(packets, initial)
        return {
            "candidate": initial["bits"],
            "accepted": final["bits"],
            "status": final["status"],
            "test": final.get("modulation"),
            "attempts": final["checks"]["attempts"],
            "assignments": final["checks"]["assignments"],
            "crc": initial["checks"]["crc12"],
        }
    if packets[0][:4] != b"PLX2":
        raise ValueError("invalid transfer type")
    r, gate = maps(packets)
    b = r.word.bits if r.word else None
    passed = bool(gate and gate["passed"])
    return {
        "candidate": b,
        "accepted": b if passed else None,
        "status": "recovered"
        if passed
        else "insufficient modulation"
        if b
        else "insufficient support",
        "test": gate,
        "attempts": r.attempts,
        "assignments": r.enumerated,
        "crc": list(r.word.crc_symbols) if b else None,
    }


def hub_task(packets):
    """Only seven homogeneous 8 KiB datagrams cross this boundary per run."""
    blind()
    t = time.process_time()
    if len({p[:4] for p in packets}) != 1:
        raise ValueError("mixed packets")
    answer = evaluate(packets)
    blind()
    return answer, round(time.process_time() - t, 5)
