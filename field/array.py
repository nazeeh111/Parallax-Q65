"""Cross-station acquisition, contested-word rejection and independent witnesses."""

from __future__ import annotations

import math
from dataclasses import replace
from itertools import chain

import numpy as np

from parallax import fec
from parallax.fusion import _check, _rescore, _run, _stack, combine
from parallax.render import display
from parallax.samples import LEAD, NS, RATE
from parallax.station import Report

from . import lattice
from .packet import read
from .radio import SHAPE, at, modes

CAP = 43.0
MISSING = 0.18
BAR = 69.0
MARGIN = 10.0
GRID = np.indices(SHAPE, dtype="f4")
GRID -= np.array([12, 2, 48], dtype="f4")[:, None, None, None]


def _prior(peak):
    return -0.5 * (
        ((GRID[0] - peak.tick) / 1.2) ** 2
        + ((GRID[1] - peak.rate) / 0.95) ** 2
        + ((GRID[2] - peak.bin) / 1.85) ** 2
    )


def _peer_map(p):
    env = p.bank.peers.copy()
    for peak in p.hints[:5]:
        env = np.maximum(env, min(16.0, peak.score) + _prior(peak))
    # Use agreement on location, not the raw amplitude of the strongest local feature.
    return np.minimum(12.0, env)


def _consensus(maps):
    ordered = np.sort(np.asarray(maps), axis=0)
    # Drop the strongest voice at each cell. A lone station may have a
    # strong line that is absent everywhere else in the network.
    return ordered[:-1].sum(axis=0) if len(maps) >= 3 else ordered.sum(axis=0)


def _cell(p, peak):
    return at(p.bank.grid, (peak.tick + 12, peak.rate + 2, peak.bin + 48))


def _near(p, peak):
    """Refine in a bounded rectangle. A distant strong line cannot win."""
    i, d, j = peak.tick + 12, peak.rate + 2, peak.bin + 48
    start = np.array([max(0, i - 1), max(0, d - 1), max(0, j - 2)])
    stop = [i + 2, d + 2, j + 3]
    cut = tuple(slice(a, b) for a, b in zip(start, stop))
    a = p.bank.grid[cut] + 1.75 * _prior(peak)[cut]
    return at(p.bank.grid, start + np.unravel_index(np.argmax(a), a.shape))


def _assemble(p, peer):
    options = list(p.hints[:1])
    if peer is not None:
        for q in modes(peer, 2):
            options.extend([_near(p, q), q])
    options.extend(
        [p.bank.peaks[0], p.hints[1], p.bank.peaks[1], *p.hints[2:], *p.bank.peaks[2:]]
    )
    seen = {}
    local_points = {q.key: q.score for q in p.hints}
    for q in options:
        peak = _cell(p, q)
        if peak.key in seen:
            continue
        s, n, k = p.bank.view(peak)
        channel = 0.7 * peak.score + 0.3 * local_points.get(peak.key, peak.score)
        if peer is not None:
            pos = (peak.tick + 12, peak.rate + 2, peak.bin + 48)
            guidance = max(-8.0, float(peer[pos] - np.max(peer)))
        else:
            guidance = 0.0
        seen[peak.key] = (replace(s, weight=0.75 * min(channel, 20.0) + 0.85 * guidance), n, k)
        if len(seen) == 6:
            break
    ranked = sorted(seen.values(), key=lambda a: -a[0].weight)
    return Report(p.tag, ranked[0][1], ranked[0][2], tuple(a[0] for a in ranked))


def _aligned(packets, maps):
    return [_assemble(p, _consensus(maps[:i] + maps[i + 1 :])) for i, p in enumerate(packets)]


def _local(r, block, single):
    # Give each solo a second, independent acquisition route. The station
    # can try a pilot-free carrier even if no other packet is available.
    _, series, guesses = lattice.tracks([block], [single], n=2)
    report = _merge(r, r, (), series[0])
    logs, w = _stack([report])
    attempts = [("local", s.ll) for s in r.states] + guesses
    return _run(
        max(s.pilot for s in r.states),
        attempts,
        logs,
        w,
        iterations=40,
        max_bases=len(attempts),
    )


def _subset(packets, maps, blocks, singles):
    # This reduced search omits the station from *every* pooled surface.
    # Rebuild its own data-only peak before attempting any carrier aliases.
    guided = _aligned(packets, maps)
    pilot = combine(guided)
    _, series, guesses = lattice.tracks(blocks, singles, n=1)
    union = [_merge(r, r, (), q) for r, q in zip(guided, series)]
    logs, w = _stack(union)
    extra = _run(0.0, guesses, logs, w, iterations=32, max_bases=len(guesses))
    return pilot, extra


def _consistent(pair):
    # Two routes do not offer two independent confirmations.
    a, b = pair
    if a.word and b.word and a.word.bits != b.word.bits:
        return replace(a, word=None)
    return a if a.word else b


def _shared(packets, maps):
    """Rebuild missing modes from the phase packets at array-supported peaks."""
    peaks = modes(_consensus(maps), 3)
    states = []
    for p in packets:
        view = []
        for q in peaks:
            for s in (_near(p, q), _cell(p, q)):
                view.append(p.bank.view(s)[0])
        states.append(view)
    return states


def _merge(r, free, shared, data):
    # Each physical track has exactly one prior, regardless of how many
    # proposal paths discovered it. No duplicated arrays in final scoring.
    unique = {}
    for s in (*r.states, *free.states, *shared):
        key = s.lag, s.hz, s.rate
        unique.setdefault(key, replace(s, weight=0.52 * min(s.pilot, 14.0)))
    for s in data:
        key = s.lag, s.hz, s.rate
        # Use one observation at this alignment. An absent pilot should
        # not force a temperature derived from noise on the data branch.
        if key not in unique or unique[key].pilot < 3.0:
            unique[key] = s
    return replace(r, states=tuple(unique.values()))


def _parts(logs, priors, words):
    """One whole-frame mixture per station. Axes are station, candidate."""
    cols = []
    for a, w in zip(logs, priors):
        v = a[:, np.arange(63), words].sum(axis=2, dtype="f8") + np.log(w[:, None])
        cols.append(np.logaddexp.reduce(v, axis=0))
    return np.stack(cols)


def _evaluate(candidates, logs, priors):
    evidence = _parts(logs, priors, np.stack([fec.encode(b) for b in candidates]))
    # The no-signal state limits the penalty of an unrelated observation.
    # The cap is essential. No single voice can meet the decision threshold.
    votes = np.minimum(CAP, np.logaddexp(np.log(MISSING), np.log1p(-MISSING) + evidence))
    total = votes.sum(axis=0)
    return {
        b: {
            "score": float(total[j]),
            "support": set(map(int, np.flatnonzero(votes[:, j] >= 3.0))),
            "votes": votes[:, j].tolist(),
            "evidence": evidence[:, j].tolist(),
        }
        for j, b in enumerate(candidates)
    }


def _decision(scores, solos, deleted):
    n = len(solos)
    seq = sorted(scores, key=lambda b: -scores[b]["score"])
    if not seq:
        return "insufficient support", None, None, None, 0
    best = seq[0]
    strength = scores[best]["score"]
    gap = strength - scores[seq[1]]["score"] if len(seq) > 1 else None
    voice = scores[best]["support"]
    contenders = [
        b for b in seq if scores[b]["score"] >= BAR and len(scores[b]["support"]) >= min(n, 3)
    ]
    # Two independent subarrays that endorse distinct messages must not
    # be merged simply because one is stronger.
    split = any(
        len(voice - scores[b]["support"]) >= 2 and len(scores[b]["support"] - voice) >= 2
        for b in contenders
        if b != best
    )
    dissent = [i for i, s in enumerate(solos) if s.word and s.word.bits != best]
    # Tolerate one contrary source only when a strong majority agrees
    # and the independent array without it reproduces that word.
    if dissent:
        i = dissent[0]
        split |= (
            len(dissent) > 1
            or len(voice) < math.ceil(2 * n / 3)
            or not deleted[i].word
            or deleted[i].word.bits != best
        )
    if split:
        status = "conflicting messages"
    elif strength < BAR or len(voice) < max(2, n // 2 + 1):
        status = "insufficient support"
    elif gap is not None and gap < MARGIN:
        status = "ambiguous list"
    else:
        status = "recovered"
    return status, best if status == "recovered" else None, strength, gap, len(contenders)


def _witness(b, logp):
    """Diagnostic only. A different decoder run produced b without this site.

    Maximize over the same alignment menus under every label permutation.
    These randomized comparisons have no path back to a decision.
    """
    word = fec.encode(b)
    rng = np.random.default_rng(550412)
    labels = (word + rng.integers(0, 64, (1023, 63))) % 64
    idx = np.arange(63)
    actual = logp[:, idx, word].sum(axis=1, dtype="f8").max()
    null = logp[:, idx, labels].sum(axis=2, dtype="f8").max(axis=0)
    return float((1 + (null >= actual).sum()) / 1024)


def _strip(packet, state, b):
    """Preserve slot provenance. A pilot can never become a data match."""
    start = LEAD * RATE + round(state.lag * RATE)
    live = packet.bank.live[start : start + 85 * NS].reshape(85, NS).all(axis=1)
    slots = np.full(85, "d", dtype="<U1")
    slots[fec.SYNC] = "p"
    if b:
        y = fec.encode(b)
        winner = state.ll[np.arange(63), y]
        ranks = np.sum(state.ll > winner[:, None], axis=1) + 1
        slots[fec.DATA] = np.where(ranks == 1, "a", np.where(ranks <= 5, "b", "d"))
    slots[~live] = "-"
    return "".join(slots)


def join(datagrams, *, audit=None):
    """A single operational decision and a trace for each input in argument order."""
    if not 2 <= len(datagrams) <= 16:
        raise ValueError("use two to sixteen distinct reports from one event")
    packets = [read(data) for data in datagrams]
    if len({p.event for p in packets}) != 1:
        raise ValueError("packets from different events")
    free = [_assemble(p, None) for p in packets]
    _check(free)
    maps = [_peer_map(p) for p in packets]
    aligned = _aligned(packets, maps)
    shared = _shared(packets, maps)
    blocks, singles = lattice.prepare(packets)
    peaks, data, guesses = lattice.tracks(blocks, singles)
    reports = [_merge(r, f, s, q) for r, f, s, q in zip(aligned, free, shared, data)]
    logs, w = _stack(reports)
    solos = [_local(r, b, a) for r, b, a in zip(free, blocks, singles)]
    first = combine(
        [
            replace(r, states=(p.bank.view(_cell(p, p.hints[0]))[0],))
            for p, r in zip(packets, free)
        ],
        mode="fixed",
    )
    local = combine(free)
    joint = combine(aligned)
    shared_attempts = [
        (f"coincident {j}", np.sum([s[j].ll for s in shared], axis=0)) for j in range(6)
    ]
    coincident = _run(0.0, shared_attempts, logs, w, iterations=32, max_bases=6)
    # This comparator has no pilot priors or pilot-derived temperatures.
    # Front-end encoding is the same for all comparators.
    blind_logs, blind_prior = _stack(
        [replace(r, states=tuple(view)) for r, view in zip(free, data)]
    )
    unlocked = _run(
        0.0, guesses, blind_logs, blind_prior, iterations=32, max_bases=len(guesses)
    )
    estimates = [joint, first, local, coincident, unlocked, *solos]
    deleted = []
    for i in range(len(packets)):
        if len(packets) == 2:
            deleted.append(solos[1 - i])
        else:
            pair = _subset(*(x[:i] + x[i + 1 :] for x in (packets, maps, blocks, singles)))
            estimates.extend(pair)
            deleted.append(_consistent(pair))
    candidates = sorted(set(chain.from_iterable(r.listed for r in estimates)))
    scores = _evaluate(candidates, logs, w) if candidates else {}
    # One complementary search can expose a second message masked by a
    # loud subgroup. It cannot provide a second vote for the first one.
    if scores:
        lead = max(scores, key=lambda b: scores[b]["score"])
        others = [i for i in range(len(packets)) if i not in scores[lead]["support"]]
        if 2 <= len(others) <= len(packets) - 2 and scores[lead]["score"] >= BAR:
            rest = _subset(*([x[i] for i in others] for x in (packets, maps, blocks, singles)))
            estimates.extend(rest)
            extra = sorted(set(chain.from_iterable(rr.listed for rr in rest)) - set(candidates))
            if extra:
                scores.update(_evaluate(extra, logs, w))
    status, bits, strength, gap, ncontend = _decision(scores, solos, deleted)
    if bits and not np.array_equal(fec.encode(bits), fec.reference(bits)):
        raise ValueError("independent encoder disagreement")
    if audit is not None:
        # Only the validation harness receives the private, ungraded
        # comparison labels. No feedback is read from the audit object.
        audit.update(
            {
                name: result.word.bits if result.word else None
                for name, result in [
                    ("first", first),
                    ("local", local),
                    ("guided", joint),
                    ("shared", coincident),
                    ("lattice", unlocked),
                ]
            }
        )
        audit["solo_words"] = [s.word.bits if s.word else None for s in solos]
        audit["solo_lists"] = [sorted(set(s.listed)) for s in solos]
        audit["solo_converged"] = [s.converged for s in solos]
        audit["local_menus"] = [[(s.lag, s.hz) for s in r.states] for r in free]
        audit["hints"] = [[(a.dt, a.hz) for a in p.hints] for p in packets]
    posterior = _rescore(bits, logs, w)[2] if bits else ()
    rows = []
    for i, (p, r, alone, omit) in enumerate(zip(packets, aligned, solos, deleted)):
        s = r.states[0]
        issues = []
        if np.mean(p.bank.live) < 0.95:
            issues.append("gaps")
        if p.hints[0].score - p.hints[1].score < 2:
            issues.append("multiple pilot peaks")
        row = {
            "index": i,
            "feeds": p.original_feeds,
            "bits_per_component": 2 // p.transmitted_feeds,
            "live_fraction": float(np.mean(p.bank.live)),
            "local": p.hints[0].json(),
            "guided": {"offset_s": s.lag, "frequency_hz": s.hz, "drift_hz_s": s.rate},
            "solo": bool(alone.word),
            "omit_recovered": bool(omit.word),
            "issues": issues,
        }
        state = s
        if bits:
            record = scores[bits]
            evidence = record["evidence"][i]
            j = int(np.argmax(posterior[i]))
            state = reports[i].states[j]
            independent = bool(omit.word and omit.word.bits == bits)
            row.update(
                evidence=evidence,
                vote=record["votes"][i],
                alignment_mass=posterior[i][j],
                track_source="data" if state.width == 2 else "pilots",
                selected_outside_menu=not any(
                    (state.lag, state.hz, state.rate) == (h.lag, h.hz, h.rate)
                    for h in free[i].states
                ),
                selected={
                    "offset_s": state.lag,
                    "frequency_hz": state.hz,
                    "drift_hz_s": state.rate,
                },
                omitted_same=independent,
                witness_p=_witness(bits, logs[i]) if independent else None,
                solo_same=bool(alone.word and alone.word.bits == bits),
                found_in_solo_list=bool(bits in alone.listed),
                other_word=bool(alone.word and alone.word.bits != bits),
            )
            if row["other_word"]:
                issues.append("different solo word")
            if evidence < 0:
                issues.append("opposes word")
        if abs(state.hz) >= 8.8 or abs(state.lag) >= 1.99:
            issues.append("search edge")
        row["slots"] = _strip(p, state, bits)
        rows.append(row)
    return {
        "status": status,
        "bits": bits,
        "text": display(bits) if bits else None,
        "checks": {
            "crc12": list(fec.crc(fec.unpack(bits))) if bits else None,
            "reencoded": bool(bits),
            "packets": len(packets),
            "bytes": sum(map(len, datagrams)),
            "unique_verified_proposals": len(scores),
            "attempts": sum(r.attempts for r in estimates),
            "assignments": sum(r.enumerated for r in estimates),
        },
        "score": strength,
        "margin": gap,
        "supported": ncontend,
        "local_only_recovered": bool(local.word),
        "joint_recovered": bool(joint.word),
        "local_only_same": bool(bits and local.word and local.word.bits == bits),
        "joint_same": bool(bits and joint.word and joint.word.bits == bits),
        "shared_same": bool(bits and coincident.word and coincident.word.bits == bits),
        "lattice_same": bool(bits and unlocked.word and unlocked.word.bits == bits),
        "fixed_same": bool(bits and first.word and first.word.bits == bits),
        "data_search": {
            "peaks": [
                {
                    "offset_s": p.dt,
                    "frequency_hz": p.hz,
                    "drift_hz_s": p.drift,
                    "overlap": p.score,
                }
                for p in peaks
            ],
            "alias_count": len(guesses),
        },
        "stations": rows,
    }
