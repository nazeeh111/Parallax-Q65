"""Operating-point and paired uncertainty calculations for the locked design."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LEVELS = np.array([-36, -34, -33, -32, -31, -30, -29, -28, -26])
DRAWS = 2000
Z = NormalDist().inv_cdf(0.975)


def wilson(k, n):
    """Two-sided 95 percent score interval, as fractions."""
    if not 0 <= k <= n or n == 0:
        raise ValueError("expected a count between zero and n")
    p = k / n
    den = 1 + Z**2 / n
    c = (p + Z**2 / (2 * n)) / den
    h = Z * math.sqrt(p * (1 - p) / n + Z**2 / (4 * n * n)) / den
    return (max(0.0, c - h) if k else 0.0, min(1.0, c + h) if k != n else 1.0)


def fraction(k, n):
    k, n = int(k), int(n)
    lo, hi = wilson(k, n)
    result = {"hits": k, "n": n, "rate": k / n, "low": lo, "high": hi}
    if k == 0:
        result["one_sided_95_upper"] = -math.expm1(math.log(0.05) / n)
    return result


def fit(y):
    """Unweighted least squares on monotone sequences along the final axis.

    Max-min characterization of the pool-adjacent-violators fit. All levels
    have equal sample size in each analysis, including bootstrap replicates.
    """
    y = np.asarray(y, dtype="f8")
    if not np.isfinite(y).all() or not y.size:
        raise ValueError("expected finite measured probabilities")
    n = y.shape[-1]
    sums = np.zeros((*y.shape[:-1], n + 1))
    np.cumsum(y, axis=-1, out=sums[..., 1:])
    out = np.empty_like(y)
    for pivot in range(n):
        best = -np.inf
        ends = np.arange(pivot + 1, n + 1)
        for start in range(pivot + 1):
            averages = (sums[..., pivot + 1 :] - sums[..., start, None]) / (ends - start)
            best = np.maximum(best, averages.min(axis=-1))
        out[..., pivot] = best
    return out


def crossing(y, levels=LEVELS):
    """First 50% crossing in the measured range. No extrapolation."""
    fitted = fit(y)
    # Subtracting adjacent cumulative sums may split an exact half-rate
    # plateau by a few ULPs. Always return the leftmost point of a tie.
    fitted[np.abs(fitted - 0.5) <= 32 * np.finfo(float).eps] = 0.5
    if fitted.shape[-1] != len(levels) or not np.all(np.diff(levels) > 0):
        raise ValueError("bad level grid")
    x = np.asarray(levels, float)
    j = np.argmax(fitted >= 0.5, axis=-1)
    i = np.maximum(0, j - 1)

    def select(index):
        return np.take_along_axis(fitted, index[..., None], axis=-1)[..., 0]

    u, v = select(i), select(j)
    w = np.divide(0.5 - u, v - u, out=np.zeros_like(u), where=v > u)
    value = x[i] + w * (x[j] - x[i])
    return np.where((fitted[..., 0] <= 0.5) & (fitted[..., -1] >= 0.5), value, np.nan)


def interval(values):
    x = np.asarray(values, float)
    finite = x[np.isfinite(x)]
    if not len(finite):
        return None, None, 0
    a, b = np.quantile(finite, [0.025, 0.975])
    return float(a), float(b), len(finite)


def bootstrap(calibration, score, truth, margin, draws=DRAWS, seed=12065017):
    """Resample paired observations and the rank cut jointly for all methods.

    calibration is [199, method]. Other inputs have [128, level, method].
    Return [draw, method, level] fractions for matched and operational tests.
    """
    rng = np.random.default_rng(seed)
    m, k = calibration.shape
    n, levels, width = score.shape
    if width != k or m != 199 or truth.shape != score.shape or margin.shape != score.shape:
        raise ValueError("unaligned inputs")
    cal_idx = rng.integers(m, size=(draws, m))
    groups = rng.integers(n, size=(draws, n))
    matched = np.empty((draws, k, levels), dtype="f4")
    accepted = np.empty_like(matched)
    counts = np.zeros((draws, n), dtype="i2")
    np.add.at(counts, (np.arange(draws)[:, None], groups), 1)
    definite = truth & (score >= 69.0) & ((margin >= 10.0) | np.isnan(margin))
    for first in range(0, draws, 24):
        loc = slice(first, min(first + 24, draws))
        sample = calibration[cal_idx[loc]]
        cut = np.partition(sample, -2, axis=1)[:, -2, :]
        all_cut = np.partition(sample.max(axis=2), -2, axis=1)[:, -2]
        for out, hits in (
            (matched, (score[None] > cut[:, None, None, :]) & truth[None]),
            (accepted, (score[None] > all_cut[:, None, None, None]) & definite[None]),
        ):
            # One draw has one multiplicity per noise slice. That same draw
            # applies to every level, both epochs and every comparison.
            total = np.einsum("bi,bilm->bml", counts[loc], hits, dtype="i4")
            out[loc] = total / n
    return {"matched": matched, "operational": accepted}


def simple(a):
    if isinstance(a, (float, np.floating)):
        return round(float(a), 8) if np.isfinite(a) else None
    if isinstance(a, np.integer):
        return int(a)
    return a


def table(path, records):
    records = list(records)
    if not records:
        raise ValueError("empty table")
    pending = path.with_suffix(".partial")
    with pending.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys(), lineterminator="\n")
        writer.writeheader()
        for record in records:
            writer.writerow({k: simple(v) for k, v in record.items()})
    pending.replace(path)
