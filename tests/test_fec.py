import numpy as np
import pytest

from parallax import fec


def test_matrix_against_upstream():
    rng = np.random.default_rng(43)
    for n in (
        [0, 2**77 - 1]
        + [1 << i for i in range(77)]
        + [int.from_bytes(rng.bytes(10), "big") >> 3 for _ in range(250)]
    ):
        b = f"{n:077b}"
        np.testing.assert_array_equal(fec.encode(b), fec.reference(b))


def test_decode_and_tamper():
    b = f"{12345678901234567890:077b}"
    y = fec.reference(b)
    obs = np.eye(64)[y] * 10
    w, e = fec.decode(obs, extrinsic=True)
    assert w.bits == b and np.isfinite(e).all()
    assert fec.decode(np.zeros_like(obs)) is None
    v = np.r_[fec.unpack(b), w.crc_symbols]
    v[14] ^= 1
    assert fec.verify(v, y, 1) is None
    v[14] ^= 1
    y[-1] ^= 1
    with pytest.raises(RuntimeError):
        fec.verify(v, y, 1)
    v[12] |= 1
    assert fec.verify(v, y, 1) is None
