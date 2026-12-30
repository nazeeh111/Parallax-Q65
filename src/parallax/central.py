"""Centralized IQ baseline. The server gets every sample, before local decisions."""

from __future__ import annotations

import numpy as np

from .fusion import _check, _mix, _run, _stack
from .station import CLOCK, DRIFT, NOM, NU, Report, _offset_candidates, analyze


def central(blocks, locals_=None):
    """Pool pilot surfaces with a single prior. Refilter the raw complex samples.

    Each candidate timing and residual shift is now shared across the network.
    This is a useful ideal-link comparison, not a sensitivity upper bound.
    """
    if locals_ is None:
        locals_ = [analyze(block) for block in blocks]
    if [b.tag for b in blocks] != [item.report.tag for item in locals_]:
        raise ValueError("local spectra do not match raw samples")
    reports = [item.report for item in locals_]
    _check(reports)
    prior = -0.5 * (
        (CLOCK[:, None, None] / (192 * 0.32)) ** 2
        + (DRIFT[None, :, None] / 1.75) ** 2
        + (NU[None, None, :] / 3.8) ** 2
    )
    surface = np.sum([r.surface for r in locals_], axis=0) - (len(locals_) - 1) * prior
    keys = _offset_candidates(surface[..., None], 4)
    if NOM not in keys:
        keys.append(NOM)
    # The raw path can evaluate alignments missing from every transmitted packet.
    full = [
        Report(r.tag, r.nlive, r.npilot, tuple(local.raw.at(key)[0] for key in keys))
        for local, r in zip(locals_, reports)
    ]
    logs, w = _stack(full)
    proposals = [
        (f"shared {j}", np.sum([a[j] for a in logs], axis=0)) for j in range(len(keys))
    ]
    proposals.append(("unquantized local", np.sum([r.states[0].ll for r in reports], axis=0)))
    proposals.append(("central soft", _mix(logs, w).sum(axis=0)))
    return _run(float(np.max(surface)), proposals, logs, w, iterations=45, max_bases=7)
