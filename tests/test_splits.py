"""Small enough to enumerate every split and each bootstrap draw directly."""

import itertools

import numpy as np
import pytest

from analysis.splits import ABSENT, blank_check, chances, curves, multiplicities


def direct(blanks, m, scores, truth):
    cuts = [sorted(b)[-2] for b in itertools.combinations(blanks, m)]
    return np.mean([(scores > cut) & truth for cut in cuts], axis=(0, 1))


def test_integrated_calibration_matches_all_subsets_with_ties():
    pool = np.array([6, 2, 4, 3, 1, 5, 7])
    assert blank_check(pool, 4) == pytest.approx(2 / 5)
    assert blank_check(np.append(pool, [ABSENT, ABSENT]), 4) == pytest.approx(2 / 5)
    with pytest.raises(ValueError, match="ties"):
        blank_check([2, 2, 2, 2, 2, 1], 4)
    with pytest.raises(ValueError, match="empty"):
        blank_check([4] + [ABSENT] * 5, 4)
    with pytest.raises(ValueError, match="invalid"):
        blank_check([1, 2, 3, np.nan], 3)
    with pytest.raises(ValueError, match="two"):
        chances(3, 1)
    signal = np.array([[0.1, 3.0, 4.0, 7.2], [1.1, 3.5, 5.8, 8.2]])
    truth = np.array([[True] * 4, [True, True, False, True]])
    rng = np.random.default_rng(277)
    b = multiplicities(rng, 69, len(pool))
    p = multiplicities(rng, 69, len(signal))
    point, boot = curves(pool, signal, truth, chances(len(pool), 4), b, p)
    np.testing.assert_allclose(point, direct(pool, 4, signal, truth))
    for i in range(len(b)):
        j = np.repeat(np.arange(len(signal)), p[i])
        expected = direct(np.repeat(pool, b[i]), 4, signal[j], truth[j])
        np.testing.assert_allclose(boot[i], expected)


def test_actual_calibration_dimensions_and_order_statistic():
    from math import comb

    x = blank_check(np.arange(498), 199)
    assert x == pytest.approx(0.01)
    # R is the descending rank of the second largest calibration value.
    weights = np.zeros(499)
    for r in range(2, 302):
        weights[r] = (r - 1) * comb(498 - r, 197) / comb(498, 199)
    assert weights.sum() == pytest.approx(1.0)
    assert ((np.arange(499) - 2) @ weights) == pytest.approx(299 * x)
    np.testing.assert_allclose(np.cumsum(weights[::-1])[::-1][1:], chances(498, 199)[:-1])
