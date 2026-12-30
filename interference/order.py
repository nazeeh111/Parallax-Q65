"""Check for modulation conditional on the observed tone histogram.

No random draws, lookup of meaningful messages or syntax checks. One joint
reordering of the 63 slots is applied in common to all receivers. This is
a veto only, never extra evidence for the word that selected the alignment.
"""

from __future__ import annotations

from copy import deepcopy

import numpy as np

from field.packet import read
from field.radio import SLOPE, STEP, Peak, _spectra
from parallax import fec
from parallax.fusion import _rescore, _stack, receive
from parallax.samples import MIDDLE, NS, RATE
from parallax.wire import unpack

TONE = 2 * np.arange(1, 65) - int(MIDDLE * NS / RATE)
MIN_AGREEMENT = 5.0
MIN_LOCAL = 1.5


def contrast(square):
    """Observed diagonal, compared with a uniformly shuffled column assignment.

    For a doubly centered square D, a random permutation sum has expectation
    zero and variance sum(D*D)/(n-1), including ties and repeated columns.
    """
    a = np.asarray(square, dtype=float)
    if a.ndim != 2 or len(a) < 2 or a.shape[1] != len(a) or not np.isfinite(a).all():
        raise ValueError("expected a finite square matrix")
    d = a - a.mean(axis=0, keepdims=True)
    d -= d.mean(axis=1, keepdims=True)
    excess = float(np.trace(d))
    variance = float(np.sum(d**2) / (len(a) - 1))
    return 0.0 if variance <= 1.0e-12 else excess / np.sqrt(variance)


def assess(tables, bits):
    word = fec.encode(bits)
    if not np.array_equal(word, fec.reference(bits)):
        raise ValueError("encoder mismatch")
    if not tables or any(x.shape != (63, 64) for x in tables):
        raise ValueError("invalid order test")
    selected = np.asarray([x[:, word] for x in tables], dtype="f8")
    local = [float(contrast(a)) for a in selected]
    z = float(contrast(selected.sum(axis=0)))
    count = sum(v >= MIN_LOCAL for v in local)
    return {
        "agreement": z,
        "support": count,
        "individual": local,
        "passed": z >= MIN_AGREEMENT and count >= min(2, len(local)),
    }


def _table(datagram, state):
    p = read(datagram)
    peak = Peak(
        round(6 * state["offset_s"]),
        round(state["drift_hz_s"] / SLOPE),
        round(state["frequency_hz"] / STEP),
        0.0,
    )
    spectrum, _ = _spectra(p.bank.z, p.bank.live, peak)
    power = np.mean(abs(spectrum[:, fec.DATA][:, :, TONE]) ** 2, axis=0)
    return np.minimum(power, 9.0)


def protect(datagrams, result):
    """Screen one PHQ1 verdict on its selected waveform positions."""
    if not result["bits"]:
        return result
    rows = result["stations"]
    tables = [_table(data, r["selected"]) for data, r in zip(datagrams, rows, strict=True)]
    gate = assess(tables, result["bits"])
    out = deepcopy(result)
    out["modulation"] = gate
    if gate["passed"]:
        return out
    # On a failed modulation check the release contains no candidate bits,
    # checksum, decoded text or candidate-specific tone ranks.
    out.update(status="insufficient modulation", bits=None, text=None)
    out["checks"].update(crc12=None, reencoded=False)
    for k in tuple(out):
        if k.endswith("_same"):
            out[k] = False
    for r in out["stations"]:
        r["slots"] = r["slots"].replace("a", "d").replace("b", "d")
        r["guided"] = r["selected"]
        for key in (
            "vote",
            "evidence",
            "other_word",
            "omitted_same",
            "solo_same",
            "found_in_solo_list",
            "witness_p",
            "selected",
            "alignment_mass",
            "track_source",
            "selected_outside_menu",
        ):
            r.pop(key, None)
        r["issues"] = [
            s for s in r["issues"] if s not in ("different solo word", "opposes word")
        ]
    return out


def maps(datagrams):
    """Apply the same veto to a PLX2 hub with arbitrary legal map depths."""
    result = receive(datagrams)
    if not result.word:
        return result, None
    reports = [unpack(data) for data in datagrams]
    logs, weights = _stack(reports)
    posterior = _rescore(result.word.bits, logs, weights)[2]
    tables = []
    for report, p in zip(reports, posterior, strict=True):
        ll = report.states[int(np.argmax(p))].ll
        tables.append(np.minimum(ll - ll.min(axis=1, keepdims=True), 9.0))
    return result, assess(tables, result.word.bits)
