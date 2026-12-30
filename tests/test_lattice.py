"""Independent reference calculations for the pilot-outage acquisition."""

import numpy as np
from scipy.special import logsumexp

from field.lattice import EDGE, LOC, TONES, WIDE, D, _free_energy, aliases, peaks
from field.radio import Peak


def test_eight_phase_prefix_against_direct_all_tones():
    rng = np.random.default_rng(512)
    a = rng.uniform(0.0, 4.0, (3, 63, len(WIDE))).astype("f4")
    # An extreme edge bin is included in some windows only. A difference
    # between two large prefix sums loses the entire ordinary signal here.
    a[0, :, 14] = 144.0
    fast = _free_energy(a)
    assert fast.shape == (3, 5, 97)
    for slope in range(5):
        for carrier in (0, 1, 3, 7, 8, 15, 45, 46, 47, 48, 49, 69, 88, 91, 96):
            loc = LOC[slope, :, carrier, None] + TONES
            scores = a[:, D[:, None], loc].astype("f8")
            exact = (logsumexp(scores, axis=2) - np.log(64)).sum(axis=1)
            np.testing.assert_allclose(fast[:, slope, carrier], exact, rtol=2.0e-12)


def test_alias_family_is_exhaustive_and_unique():
    for k in range(-48, 49):
        a = Peak(0, 0, k, 0.0)
        group = list(aliases([a, a]))
        assert [p.bin for p in group] == [i for i in range(-48, 49) if (i - k) % 8 == 0]
        assert len(group) in (12, 13)


def test_evidence_for_constant_rows_is_zero():
    a = np.zeros((25, 63, 64 * 8 + 2 * EDGE + 1), dtype="f4")
    b = a + np.float32(2.0)
    refs = peaks([a, b], [_free_energy(a), _free_energy(b)])
    assert all(abs(p.score) < 1.0e-9 for p in refs)
