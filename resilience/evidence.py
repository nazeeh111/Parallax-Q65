"""Exact adversarial deletion of data-tone support at fixed decoded tracks.

The scale is the original full-matrix permutation RMS. It stays fixed for
every deletion. No deleted data are re-decoded or used to propose a word.
"""

from __future__ import annotations

from copy import deepcopy

import numpy as np

from interference.order import MIN_AGREEMENT, MIN_LOCAL, _table
from parallax import fec
from parallax.wire import unpack

BUDGET = 3


def residuals(scores, labels, alphabet=64):
    """Return worst excess for 0..alphabet deletions, and unmasked RMS scales.

    scores[i,t,j] measures tone labels[j] at observed slot t on radio i.
    All occurrences of a tone leave together. A deletion removes its
    observed diagonal energy AND its expected energy under permutation.
    """
    a = np.asarray(scores, dtype=float)
    y = np.asarray(labels)
    n = len(y)
    if (
        a.ndim != 3
        or not len(a)
        or n < 2
        or a.shape[1:] != (n, n)
        or not np.isfinite(a).all()
        or y.ndim != 1
        or y.dtype.kind not in "iu"
        or (y < 0).any()
        or (y >= alphabet).any()
    ):
        raise ValueError("invalid tone evidence")
    centered = a - a.mean(axis=1, keepdims=True)
    hit = np.diagonal(centered, axis1=1, axis2=2)
    by_tone = np.stack([np.bincount(y, weights=h, minlength=alphabet) for h in hit])
    loss = np.sort(np.maximum(by_tone, 0), axis=1)[:, ::-1]
    removed = np.pad(np.cumsum(loss, axis=1), ((0, 0), (1, 0)))
    excess = by_tone.sum(axis=1, keepdims=True) - removed
    d = centered - centered.mean(axis=2, keepdims=True)
    # Use one common permutation for the array. Include the cross terms.
    all_d = np.concatenate([d, d.sum(axis=0, keepdims=True)])
    variance = (all_d * all_d).sum(axis=(1, 2)) / (n - 1)
    scale = np.where(variance > 1.0e-12, np.sqrt(variance), np.inf)
    return excess, scale


def certificate(scores, labels):
    excess, scale = residuals(scores, labels)
    local = excess / scale[:-1, None]
    joint = excess.sum(axis=0) / scale[-1]
    sites = (local >= MIN_LOCAL).sum(axis=0)
    passed = (joint >= MIN_AGREEMENT) & (sites >= 2)
    return {
        "budget": BUDGET,
        "agreement": float(joint[BUDGET]),
        "individual": local[:, BUDGET].tolist(),
        "support": int(sites[BUDGET]),
        "radius": int(np.flatnonzero(passed)[-1]) if passed.any() else -1,
        "passed": bool(passed[BUDGET]),
    }


def _selected(packet, row, y, phase):
    if phase:
        values = _table(packet, row["selected"])
    else:
        table = unpack(packet).states[int(np.argmax(row["posterior"]))].ll
        values = np.minimum(table - table.min(axis=1, keepdims=True), 9.0)
    return values[:, y]


def _withhold(result):
    """Drop all payload and word-dependent display fields. No runner-up."""
    result.update(bits=None, text=None, status="insufficient frequency diversity")
    result["checks"].update(crc12=None, reencoded=False)
    for k in result:
        if k.endswith("_same"):
            result[k] = False
    for r in result["stations"]:
        if "slots" in r:
            r["slots"] = r["slots"].replace("a", "d").replace("b", "d")
            r["guided"] = r["selected"]
            r["issues"] = [
                s for s in r["issues"] if s not in ("different solo word", "opposes word")
            ]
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
            "posterior",
        ):
            r.pop(key, None)


def certify(packets, result):
    if not result["bits"]:
        return result
    if not result["modulation"]["passed"]:
        raise ValueError("cannot certify an unmodulated word")
    y = fec.reference(result["bits"])
    phase = result["format"] == "phase"
    scores = [
        _selected(data, row, y, phase)
        for data, row in zip(packets, result["stations"], strict=True)
    ]
    decision = deepcopy(result)
    decision["diversity"] = certificate(scores, y)
    if not decision["diversity"]["passed"]:
        _withhold(decision)
    return decision
