"""Validation workers. Two separate CPU process pools and no label API."""

from __future__ import annotations

import hashlib
import sys
import time


def boundary():
    forbidden = (
        "parallax.catalog",
        "parallax.challenge",
        "parallax.inject",
        "parallax.corpus",
        "field.validate",
        "field.corpus",
        "field.demo",
    )
    if any(k in sys.modules for k in forbidden):
        raise RuntimeError("unblinded worker")


def stations(blocks):
    """One local measurement at a time, with a tuned full-precision solo."""
    from . import lattice
    from .array import _assemble, _local
    from .packet import Packet, send
    from .radio import Bank

    boundary()
    t = time.process_time()
    packets = []
    reference = {
        "solo_words": [],
        "solo_lists": [],
        "solo_converged": [],
        "bp": 0,
        "assignments": 0,
    }
    for x in blocks:
        packets.append(send(x))
        bank = Bank(x)
        raw = Packet(x.tag, b"", len(x.iq), len(x.iq), bank.peaks, bank)
        space, tables = lattice.prepare([raw])
        single = _local(_assemble(raw, None), space[0], tables[0])
        reference["solo_words"].append(single.word.bits if single.word else None)
        reference["solo_lists"].append(single.listed)
        reference["solo_converged"].append(single.converged)
        reference["bp"] += single.attempts
        reference["assignments"] += single.enumerated
    boundary()
    return packets, reference, round(time.process_time() - t, 5)


def hub(packets):
    """The hub receives only the bytes on the wire in randomized order."""
    from .array import join

    boundary()
    if not all(type(p) is bytes and len(p) == 8192 for p in packets):
        raise TypeError("expected anonymous fixed-size bytes")
    start = time.process_time()
    audit = {}
    result = join(packets, audit=audit)
    result.pop("text")
    evidence = hashlib.sha256(b"".join(packets)).hexdigest()
    boundary()
    return result, audit, evidence, round(time.process_time() - start, 5)
