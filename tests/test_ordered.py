from math import comb

import numpy as np
import pytest

from parallax import fec
from parallax.inject import message


def test_erased_prefix_and_second_choices():
    rng = np.random.default_rng(2501)
    for _ in range(12):
        bits = message(rng)
        y = fec.reference(bits)
        obs = np.eye(64)[y] * 9
        obs[:35] = 0
        attempts, hits = fec.ordered(obs)
        assert attempts == sum(comb(15, k) * 3**k for k in range(4))
        assert bits in {h.bits for h in hits}
        rows = [36, 47, 59]
        obs[rows, (y[rows] + 1) % 64] = 22
        assert bits in {h.bits for h in fec.ordered(obs)[1]}
    assert fec.ordered(np.zeros((63, 64))) == (0, [])
    with pytest.raises(ValueError):
        fec.ordered(obs, order=5)


def test_basis_changes():
    rng = np.random.default_rng(456)
    for _ in range(25):
        bits = message(rng)
        y = fec.reference(bits)
        obs = np.eye(64)[y] * rng.uniform(1.0, 10.0, (63, 1))
        assert bits == fec.ordered(obs, order=0)[1][0].bits
