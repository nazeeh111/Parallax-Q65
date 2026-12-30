import numpy as np

from parallax.catalog import FS, HEADERS, allowed, projected, sanitize
from parallax.front import LEAD, MIDDLE, RATE, channelize, coverage


def test_acquisition():
    assert len(allowed()) == 26
    for key in allowed():
        meta = projected(HEADERS[key])
        meta["global"].update({"core:description": "untrusted", "core:author": "untrusted"})
        assert sanitize(meta) == HEADERS[key]
    assert coverage("1158", "lovell")["data"]["intact"] == 63
    assert coverage("1151", "markii")["data"]["erased"] > 25


def test_raw_chirp_and_adjacent_rejection():
    # Independent phase generator, noninteger alignment and a continuous
    # phase across all block boundaries.
    st = 3.27
    c = [32460.3, -0.214, 1.5e-6, 0]
    t = np.arange(FS * 5) / FS - st
    f = -34000
    ph = c[0] * t + c[1] * t * t / 2 + c[2] * t**3 / 3 + t * (f + 7.5)
    z = 90 * np.exp(2j * np.pi * ph)
    x = np.round(np.stack((z.real, z.imag), axis=1)).astype("<i2")
    y = channelize(x, st, c, [f, f + 192], seconds=4)
    want = np.exp(2j * np.pi * (7.5 - MIDDLE) * (np.arange(4 * RATE) / RATE - LEAD))
    assert np.max(abs(y[0] / (90 * np.sqrt(FS / RATE)) - want)) < 0.01
    assert np.linalg.norm(y[1]) < 0.001 * np.linalg.norm(y[0])
