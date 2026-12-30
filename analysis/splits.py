"""Post-score check of matched candidate risk over all calibration splits.

No extra receiver calls. Average the original strict second-largest test,
including its finite calibration sample, before estimating a crossing.
"""

from __future__ import annotations

from math import comb

import numpy as np

from .stats import DRAWS, LEVELS, crossing, interval

ABSENT = -1.0e9


def chances(total, calibration):
    """Entry k gives Pr(at most one of k equal-or-larger values is drawn)."""
    if not 2 <= calibration <= total:
        raise ValueError("a calibration set must contain at least two observations")
    denom = comb(total, calibration)
    return np.array(
        [
            (comb(total - k, calibration) + k * comb(total - k, calibration - 1)) / denom
            for k in range(total + 1)
        ]
    )


def blank_check(blanks, calibration):
    """Hold each blank out and integrate over calibration sets from the others.

    In every group of m+1 the highest two scores win, provided both
    exist and the second does not tie the third. Never promote an empty
    candidate list or jitter a tie to force equality.
    """
    pool = np.sort(np.asarray(blanks, dtype=float))
    n = len(pool)
    if not np.isfinite(pool).all() or np.any(pool < ABSENT):
        raise ValueError("invalid blank scores")
    equal_or_larger = n - 1 - np.searchsorted(pool, pool, side="left")
    weights = chances(n - 1, calibration)[equal_or_larger]
    rate = np.mean(np.where(pool > ABSENT, weights, 0.0))
    if not np.isclose(rate, 2 / (calibration + 1), rtol=0.0, atol=1.0e-14):
        raise ValueError("ties or empty lists preclude exact matching")
    return rate


def multiplicities(rng, draws, size):
    indices = rng.integers(size, size=(draws, size))
    draws_by_group = np.zeros((draws, size), dtype="i4")
    np.add.at(draws_by_group, (np.arange(draws)[:, None], indices), 1)
    return draws_by_group


def curves(blanks, scores, truth, lookup, negatives, positives):
    """One method. Whole-pair bootstrap weights are shared across methods.

    The empirical curve and each bootstrap curve integrate over *all*
    calibration subsets. Compute the number of higher blank scores by
    cumulative multiplicities in score order. No sampled subset is needed.
    """
    n = len(scores)
    order = np.argsort(-blanks)
    ranks = np.searchsorted(-blanks[order], -scores, side="right")
    if np.any(truth & (scores <= ABSENT)):
        raise ValueError("empty list cannot give a correct word")
    point = (truth * lookup[ranks]).mean(axis=0)
    boot = np.zeros((len(negatives), scores.shape[1]))
    for start in range(0, len(negatives), 64):
        sl = slice(start, start + 64)
        count = np.pad(negatives[sl, :][:, order], ((0, 0), (1, 0)))
        np.cumsum(count, axis=1, out=count)
        chance = lookup[count[:, ranks]] * truth
        boot[sl] = np.einsum("ij,ijk->ik", positives[sl], chance) / n
    return point, boot


def split_rows(names, study, sizes, draws=DRAWS, seed=650498):
    """Diagnostic only. The two original receiver gates remain unchanged."""
    signals = study["inject"]
    blanks = np.concatenate([study[k]["score"] for k in ("cal", "off")])
    n = len(blanks)
    m = len(study["cal"]["score"])
    lookup = chances(n, m)
    rng = np.random.default_rng(seed)
    negatives = multiplicities(rng, draws, n)
    positives = multiplicities(rng, draws, len(signals["score"]))
    rows, values, boot = [], {}, {}
    for j, method in enumerate(names):
        rate = blank_check(blanks[:, j], m)
        point, cloud = curves(
            blanks[:, j],
            signals["score"][..., j],
            signals["proposed_exact"][..., j].astype(bool),
            lookup,
            negatives,
            positives,
        )
        values[method] = float(crossing(point))
        boot[method] = crossing(cloud)
        lo, hi, finite = interval(boot[method])
        rows.append(
            {
                "method": method,
                "bytes_per_radio_epoch": sizes.get(method.split("/")[1]),
                "ordinary_blanks": n,
                "calibration_pairs": m,
                "mean_blank_rate": rate,
                "signal_pairs": len(signals["score"]),
                **{f"hit_at_{x}": v for x, v in zip(LEVELS, point, strict=True)},
                "snr50_db": values[method],
                "snr50_lo": lo,
                "snr50_hi": hi,
                "finite_draws": finite,
                "draws": draws,
            }
        )
    for row in rows:
        method = row["method"]
        reference = method.split("/")[0] + "/four4"
        lo, hi, finite = interval(boot[method] - boot[reference])
        row.update(
            reference=reference,
            gain_for_reference_db=values[method] - values[reference],
            gain_lo=lo,
            gain_hi=hi,
            paired_draws=finite,
        )
    return rows
