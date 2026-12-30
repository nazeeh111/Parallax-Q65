"""Station and hub jobs with no case identity, simulation or truth arguments."""

from __future__ import annotations

import sys
import time

from field import lattice
from field.array import _assemble, _local
from field.packet import Packet
from field.radio import Bank
from field.receiver import frame, parent_result
from interference.filter import suppress
from interference.worker import blind
from parallax.fusion import receive, tuned
from parallax.station import analyze

from .evidence import certify
from .notch import clean


def boundary():
    blind()
    if any(
        x in sys.modules for x in ("resilience.bank", "resilience.scene", "resilience.study")
    ):
        raise RuntimeError("unblinded diversity worker")


def raw_search(x):
    bank = Bank(x)
    radio = Packet(x.tag, b"", len(x.iq), len(x.iq), bank.peaks, bank)
    blocks, values = lattice.prepare([radio])
    return (_local(_assemble(radio, None), blocks[0], values[0]), tuned(analyze(x)))


def solo_record(rows):
    return {
        "accepted": any(r.word for r in rows),
        "converged": any(r.converged for r in rows),
        "listed": sorted({b for r in rows for b in r.listed}),
        "calls": sum(r.attempts for r in rows),
        "assignments": sum(r.enumerated for r in rows),
    }


def stations(blocks, compare_raw):
    boundary()
    t = time.process_time()
    prior, after, raw = [], [], []
    first = tracks = 0
    for x in blocks:
        old, removed = suppress(x)
        new, n = clean(old)
        first += int(removed is not None)
        tracks += n
        tag = x.tag
        p = tuple(frame(old, "", tag, kind) for kind in ("phase", "maps"))
        prior.append(p)
        after.append(tuple(frame(new, "", tag, kind) for kind in ("phase", "maps")) if n else p)
        if compare_raw:
            results = raw_search(x)
            if new is not x:
                results += raw_search(new)
            raw.append(solo_record(results))
    boundary()
    return (
        tuple(zip(*prior, strict=True)) + tuple(zip(*after, strict=True)),
        {
            "raw": raw,
            "coherent": first,
            "notches": tracks,
            "station_s": round(time.process_time() - t, 5),
        },
    )


def hub(packets):
    boundary()
    if len(packets) != 7 or not all(type(p) is bytes and len(p) == 8192 for p in packets):
        raise ValueError("unexpected transfer budget")
    t = time.process_time()
    audit = {}
    before = parent_result(packets, audit=audit)
    after = certify(packets, before)
    if before["format"] == "phase":
        packet = {
            "accepted": any(audit["solo_words"]),
            "converged": any(audit["solo_converged"]),
            "listed": sorted({b for v in audit["solo_lists"] for b in v}),
        }
    else:
        # Additional standalone map searches can only veto the strict designation.
        packet = solo_record([receive([p]) for p in packets])
    boundary()
    return {
        "before": before["bits"],
        "crc": before["checks"]["crc12"],
        "after": after["bits"],
        "diversity": after.get("diversity"),
        "calls": before["checks"]["attempts"],
        "assignments": before["checks"]["assignments"],
        "solo": packet,
        "hub_s": round(time.process_time() - t, 5),
    }
