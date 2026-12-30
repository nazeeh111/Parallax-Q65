"""Propose with channel and code information. Score each observation once."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.special import logsumexp, softmax

from . import fec
from .wire import unpack


@dataclass(frozen=True)
class Result:
    sync: float
    word: fec.Word | None
    evidence: float | None
    method: str | None
    attempts: int
    alternatives: int
    contributions: tuple[float, ...] = ()
    posterior: tuple[tuple[float, ...], ...] = ()
    enumerated: int = 0
    best_score: float | None = None
    bp_pass: bool = False
    gap: float | None = None
    converged: tuple[str, ...] = ()
    proposed: str | None = None
    listed: tuple[str, ...] = ()

    def json(self):
        return asdict(self)


def _logrel(x):
    """Ratio to a uniform, independent tone at each dwell."""
    return np.asarray(x - logsumexp(x, axis=-1, keepdims=True) + np.log(64.0), np.float32)


def _check(reports):
    feeds = [r.tag[i : i + 8] for r in reports for i in (0, 8) if r.tag[i : i + 8] != bytes(8)]
    if len(feeds) != len(set(feeds)) or len(feeds) < len(reports):
        raise ValueError("missing or duplicate input feed")
    if not reports or len(reports) > 32 or len({r.tag for r in reports}) != len(reports):
        raise ValueError("missing, excessive or duplicated observations")


def _sync(reports):
    """One statistic per observation. Conservative penalty for a selected second state."""
    return float(sum(max(s.weight for s in r.states) for r in reports))


def _stack(reports):
    _check(reports)
    # The two choices are mutually exclusive. A probability, never a second count.
    p = [np.array([s.weight for s in r.states]) for r in reports]
    weights = [softmax(np.maximum(-40.0, 0.62 * (v - v.max()))) for v in p]
    logs = [_logrel(np.stack([s.ll for s in r.states])) for r in reports]
    return logs, weights


def _mix(logs, weights):
    """Fractional log likelihoods for proposing a word. Coefficients sum to one per site."""
    return np.stack(
        [np.sum(a * w[:, None, None], axis=0, dtype="f4") for a, w in zip(logs, weights)]
    )


def _cavity(mix, logs, weights, external):
    """Remove an entire observation before allowing the code to inform its alignment.

    This is proposal generation. The held-out site cannot be in its own prior.
    Every reweighted array *replaces* its old version. Final word scores use
    the original pilot priors and exact whole-frame marginalization.
    """

    updated = []
    for i, (h, prior) in enumerate(zip(logs, weights)):
        if len(h) == 1 or prior.max() > 0.995:
            updated.append(prior)
            continue
        outside = np.sum([row for j, row in enumerate(mix) if i != j], axis=0)
        ex = external(outside, iterations=10)
        ex = np.clip(ex, 0.0, 1.0)
        q = softmax(outside + np.log(ex + 1.0e-8), axis=1)
        match = np.einsum("htk,tk->ht", np.exp(h), q)
        agreement = np.clip(np.log(np.maximum(match, 1.0e-7)), -2.0, 2.0).sum(axis=1)
        updated.append(softmax(np.log(prior) + 0.62 * agreement))
    return updated


def _rescore(bits, logs, weights):
    word = fec.encode(bits)
    parts = []
    posterior = []
    for a, w in zip(logs, weights):
        # Uniform-likelihood contribution is zero for every erased dwell.
        score = np.log(w) + a[:, np.arange(63), word].sum(axis=1, dtype="f8")
        parts.append(float(logsumexp(score)))
        posterior.append(tuple(map(float, softmax(score))))
    return float(sum(parts)), tuple(parts), tuple(posterior)


# Frozen minimum in natural logarithms. A list member alone is NOT a
# message recovery, even if its reconstructed CRC agrees.
MIN_SCORE = 69.0
MIN_GAP = 10.0


def _run(sync, proposals, logs, weights, iterations=32, max_bases=3):
    seen = set()
    accepted = {}
    bases = []
    bp = False
    enumerated = 0
    # Explicit fixed cap. Do not stop the search on an early hit.
    for name, x in proposals:
        x = np.asarray(x, dtype="f4")
        key = x.tobytes()
        if key in seen:
            continue
        seen.add(key)
        hit = fec.decode(x, iterations=iterations)
        if hit is not None:
            accepted.setdefault(hit.bits, (hit, name))
        if not name.endswith(" high"):
            bases.append((name, x))
    chosen = bases[:max_bases]
    if bases and max_bases and max_bases <= 3:
        name, x = bases[min(1, len(bases) - 1)]
        ex = fec.external(x, iterations=7)
        chosen.append((name + " posterior", x + 0.72 * np.log(ex + 1.0e-7)))
    for name, x in chosen:
        total, hits = fec.ordered(x, order=3, radix=4)
        enumerated += total
        for hit in hits:
            accepted.setdefault(hit.bits, (hit, "list " + name))
    if not accepted:
        return Result(sync, None, None, None, len(seen), 0, enumerated=enumerated)
    # The list was proposed with the code, but the evidence is recomputed
    # strictly from each unique observation and its original pilot weights.
    items = list(accepted.values())
    converged = tuple(hit.bits for hit, label in items if hit.iterations > 0)
    words = np.stack([fec.encode(h.bits) for h, _ in items])
    values = np.zeros(len(items))
    for a, w in zip(logs, weights):
        q = a[:, np.arange(63), words].sum(axis=2, dtype="f8") + np.log(w[:, None])
        values += np.logaddexp.reduce(q, axis=0)
    best = int(np.argmax(values))
    value = float(values[best])
    bp = any(h.iterations > 0 and v >= MIN_SCORE for (h, _), v in zip(items, values))
    # Compare to the strongest distinct competitor in the *searched* list.
    gap = value - float(np.partition(values, -2)[-2]) if len(values) > 1 else None
    if value < MIN_SCORE or (gap is not None and gap < MIN_GAP):
        return Result(
            sync,
            None,
            None,
            None,
            len(seen),
            len(accepted),
            enumerated=enumerated,
            best_score=value,
            bp_pass=bp,
            gap=gap,
            converged=converged,
            proposed=items[best][0].bits,
            listed=tuple(accepted),
        )
    hit, name = items[best]
    value, parts, posterior = _rescore(hit.bits, logs, weights)
    return Result(
        sync,
        hit,
        value,
        name,
        len(seen),
        len(accepted),
        parts,
        posterior,
        enumerated,
        value,
        bp,
        gap,
        converged,
        hit.bits,
        tuple(accepted),
    )


def combine(reports, mode="cavity"):
    logs, weights = _stack(reports)
    sync = _sync(reports)
    hard = np.sum([a[0] for a in logs], axis=0)
    if mode == "fixed":
        return _run(sync, [("MAP", hard)], [a[:1] for a in logs], [np.ones(1) for _ in reports])
    mix = _mix(logs, weights)
    proposals = [("MAP", hard), ("mean", mix.sum(axis=0))]
    if mode == "cavity":
        if len(reports) > 1:
            post = _cavity(mix, logs, weights, fec.external)
            proposals.append(("leave-one-out", _mix(logs, post).sum(axis=0)))
            aligned = np.sum([a[np.argmax(w)] for a, w in zip(logs, post)], axis=0)
            proposals.append(("leave-one-out MAP", aligned))
    elif mode != "mean":
        raise ValueError("unknown fusion mode")
    return _run(sync, proposals, logs, weights)


def receive(datagrams, mode="cavity"):
    return combine([unpack(x) for x in datagrams], mode)


def tuned(local):
    from .station import Report, mode_key

    r = local.report
    states = tuple({mode_key(s): s for s in local.candidates + (local.nominal,)}.values())
    logs, weights = _stack([Report(r.tag, r.nlive, r.npilot, states)])
    choices = []
    for i, s in enumerate(states):
        choices.append((f"local {i}", s.ll))
        if i < 3 or s is local.nominal:
            choices.append((f"local {i} high", s.ll * 1.5))
    return _run(_sync([r]), choices, logs, weights, iterations=40, max_bases=7)


def power_stack(locals_, nominal=False):
    reports = [d.report for d in locals_]
    _check(reports)
    if nominal:
        x = np.sum([a.nominal.ll for a in locals_], axis=0)
    else:
        x = np.sum([np.minimum(a.power, 24.0) for a in locals_], axis=0)
    x -= x.max(axis=1, keepdims=True)
    x = x / np.sqrt(len(locals_))
    return _run(
        _sync(reports),
        [("stack", x * 0.75), ("stack high", x * 1.1)],
        [_logrel(x[None])],
        [np.ones(1)],
    )
