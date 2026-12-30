import numpy as np
import pytest
from scipy.optimize import isotonic_regression

from analysis.stats import bootstrap, crossing, fit, fraction, interval, wilson


def test_pava_against_a_different_algorithm():
    y = np.random.default_rng(101).uniform(size=(6, 10, 9))
    actual = fit(y)
    for index in np.ndindex(6, 10):
        np.testing.assert_allclose(actual[index], isotonic_regression(y[index]).x, atol=1e-14)


def test_bracketing_plateaus_and_unresolved_intervals():
    data = [
        [0.2, 0.5, 0.5, 0.6],
        [0.2, 0.4, 0.6, 0.8],
        [0.33, 0.43, 0.4, 0.2],
        [0.7, 0.8, 0.8, 0.6],
        [0.5, 0.5, 0.5, 0.5],
    ]
    a = crossing(data, [-36, -34, -30, -27])
    np.testing.assert_allclose(a, [-34, -32, np.nan, np.nan, -36], equal_nan=True)
    assert interval(a)[2] == 3
    assert interval([np.nan]) == (None, None, 0)
    assert np.isclose(crossing([0.4, 0.6], [-34, -32]), -33)


def test_paired_bootstrap_resamples_calibration_and_random_challenges():
    n = 14
    seed = 204
    rng = np.random.default_rng(3201)
    calibration = rng.uniform(20.0, 90.0, size=(199, 3))
    scores = rng.uniform(50.0, 110.0, size=(128, 9, 3))
    labels = rng.uniform(size=scores.shape) > 0.13
    gap = rng.uniform(2.0, 35.0, size=scores.shape)
    gap[::7] = np.nan
    actual = bootstrap(calibration, scores, labels, gap, draws=n, seed=seed)
    rng = np.random.default_rng(seed)
    cutidx = rng.integers(199, size=(n, 199))
    groups = rng.integers(128, size=(n, 128))
    for j, g in enumerate(groups):
        cut = np.sort(calibration[cutidx[j]], axis=0)[-2]
        global_cut = sorted(np.max(calibration[cutidx[j]], axis=1))[-2]
        expected = labels[g] & (scores[g] > cut)
        np.testing.assert_equal(actual["matched"][j], expected.mean(axis=0).T)
        op = (
            labels[g]
            & (scores[g] > global_cut)
            & (scores[g] >= 69.0)
            & (np.isnan(gap[g]) | (gap[g] >= 10.0))
        )
        np.testing.assert_equal(actual["operational"][j], op.mean(axis=0).T)


def test_rare_errors():
    assert fraction(0, 299)["one_sided_95_upper"] == pytest.approx(0.0099691, rel=0.0001)
    assert wilson(0, 299)[0] == 0.0
    assert wilson(299, 299)[1] == 1.0
    with pytest.raises(ValueError):
        wilson(1, 0)
