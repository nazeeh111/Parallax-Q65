"""Public receiver. Both wire formats require evidence of time variation."""

from __future__ import annotations

from dataclasses import replace

from interference.filter import suppress
from interference.order import maps, protect
from parallax.render import display
from parallax.station import analyze, expanded
from parallax.wire import pack, unpack
from resilience.evidence import certify
from resilience.notch import clean

from .array import join
from .packet import LENGTH, send


def frame(block, event, tag, format_name):
    if format_name == "phase":
        return send(block, event, tag)
    if format_name != "maps" or event:
        raise ValueError("map datagrams have no event field")
    obs = replace(expanded(analyze(block)), tag=tag)
    return pack(obs, 4, 4)


def encode(block, event, tag, format_name="phase"):
    after, removed = suppress(block)
    final, tracks = clean(after)
    return frame(final, event, tag, format_name), bool(removed or tracks)


def decode(packets, *, audit=None):
    return certify(packets, parent_result(packets, audit=audit))


def parent_result(packets, *, audit=None):
    if not 2 <= len(packets) <= 16 or any(len(p) != LENGTH for p in packets):
        raise ValueError("use 2 to 16 complete packets")
    types = {p[:4] for p in packets}
    if types == {b"PHQ1"}:
        result = protect(packets, join(packets, audit=audit))
        result["format"] = "phase"
        return result
    if types != {b"PLX2"} or any(p[4:7] != bytes([2, 4, 4]) for p in packets):
        raise ValueError("use one homogeneous set of PHQ1 or four-map PLX2 packets")
    outcome, gate = maps(packets)
    bits = outcome.word.bits if gate and gate["passed"] else None
    status = (
        "recovered" if bits else "insufficient modulation" if gate else "insufficient support"
    )
    stations = []
    for j, frame in enumerate(packets):
        p = unpack(frame)
        r = {
            "index": j,
            "live_data": p.nlive,
            "live_pilots": p.npilot,
            "hypotheses": [s.info() for s in p.states],
        }
        if bits:
            r.update(evidence=outcome.contributions[j], posterior=outcome.posterior[j])
        stations.append(r)
    return {
        "format": "maps",
        "status": status,
        "score": outcome.best_score,
        "margin": outcome.gap,
        "modulation": gate,
        "bits": bits,
        "text": display(bits) if bits else None,
        "checks": {
            "crc12": list(outcome.word.crc_symbols) if bits else None,
            "reencoded": bool(bits),
            "packets": len(packets),
            "bytes": sum(map(len, packets)),
            "unique_verified_proposals": outcome.alternatives,
            "attempts": outcome.attempts,
            "assignments": outcome.enumerated,
        },
        "stations": stations,
    }
