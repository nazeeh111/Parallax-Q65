"""Blinded scoring worker. No file names, times, station labels, or truth input."""

from __future__ import annotations

from itertools import chain

from .central import central
from .fusion import power_stack, receive, tuned
from .station import analyze, expanded
from .wire import pack


def network(blocks, local, full=True):
    p = [pack(item.report) for item in local]
    out = {
        "pair8": receive(p),
        "four4": receive([pack(expanded(item), 4, 4) for item in local]),
        "fixed": receive([pack(item.report, 8, 1) for item in local], "fixed"),
        "power": power_stack(local),
        "geometry": power_stack(local, nominal=True),
        "central": central(blocks, local),
    }
    if full:
        out["mean"] = receive(p, "mean")
        for k in (1, 2):
            out[f"four{k}"] = receive([pack(expanded(item), k, 4) for item in local])
        for k in (1, 2, 4):
            out[f"pair{k}"] = receive([pack(item.report, k) for item in local])
    return out


def _record(out, group, values):
    for name, value in values.items():
        out[group + "/" + name] = value.json()


def trial(epochs, omit, details=False):
    """Same full search for science, injection and controls.

    The order of the anonymous stations corresponds across epochs so the
    averaging baseline can pair repeats. Omission is a numerical index.
    """
    if len(epochs) != 2 or len(epochs[0]) != len(epochs[1]) or len(epochs[0]) < 3:
        raise ValueError("expected two matching arrays")
    n = len(epochs[0])
    if not 0 <= omit < n:
        raise ValueError("invalid ablation index")
    # No duplicated streams across epochs, even in an ablation.
    from .fusion import _check
    from .station import Report

    _check([Report(b.tag, 0, 0, ()) for b in chain.from_iterable(epochs)])
    results = {}
    details_out = []
    records = []
    # The single-epoch estimators run to completion before constructing any
    # repeat products. Local IQ is never passed to a distributed fusion call.
    for e, blocks in enumerate(epochs):
        local = [analyze(b) for b in blocks]
        records.append(local)
        _record(results, str(e), {f"solo{i}": tuned(x) for i, x in enumerate(local)})
        _record(results, str(e), network(blocks, local))
        if details:
            details_out.append(
                [
                    {
                        "live_data": x.report.nlive,
                        "live_sync": x.report.npilot,
                        "hypotheses": [s.info() for s in expanded(x).states],
                        "nominal": x.nominal.info(),
                    }
                    for x in local
                ]
            )
    allobs = records[0] + records[1]
    allblocks = epochs[0] + epochs[1]
    _record(
        results,
        "both",
        {f"average{i}": power_stack([records[0][i], records[1][i]]) for i in range(n)},
    )
    _record(results, "both", network(allblocks, allobs, False))
    for group, blocks, local in [
        ("0", epochs[0], records[0]),
        ("1", epochs[1], records[1]),
        ("both", allblocks, allobs),
    ]:
        keep = [i for i in range(len(local)) if i % n != omit]
        _record(
            results,
            group + "-omit",
            network([blocks[i] for i in keep], [local[i] for i in keep], False),
        )
    return results, details_out
