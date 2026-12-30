"""The release should abstain even on a checksum-valid stationary tone."""

from __future__ import annotations

from itertools import permutations

import numpy as np
import pytest

from field.array import join
from field.demo import example
from field.packet import send
from field.receiver import decode, encode
from interference.filter import T, suppress
from interference.order import contrast, protect
from parallax.samples import Block, N
from parallax.station import analyze, expanded
from parallax.wire import pack


def test_closed_form_permutation_including_tied_columns():
    rng = np.random.default_rng(247811)
    a = rng.normal(size=(6, 4))[:, [0, 2, 3, 2, 0, 1]]
    a[3] = 0.0
    row = np.arange(len(a))
    values = np.array([a[row, cols].sum() for cols in permutations(row)])
    expected = (np.trace(a) - values.mean()) / values.std()
    assert contrast(a) == pytest.approx(expected, abs=1.0e-12)
    assert contrast(a + np.arange(6)[None, :] + np.arange(6)[:, None]) == pytest.approx(
        expected
    )
    assert contrast(np.tile(a[:, :1], (1, 6))) == 0.0
    with pytest.raises(ValueError):
        contrast(a[:, :-1])


def test_coherent_projection_preserves_gaps_and_skips_short_lines():
    rng = np.random.default_rng(551405)
    x = (rng.standard_normal((2, N)) + 1j * rng.standard_normal((2, N))) / np.sqrt(2.0)
    x = x.astype("c8")
    ref = x.copy()
    f, d = -41.63, 0.0054
    line = np.exp(2j * np.pi * (f * T + 0.5 * d * T**2))
    y = x + np.asarray([0.28, 0.22j])[:, None] * line
    y[:, 1600:6100] = 0
    clean, fit = suppress(Block(y.astype("c8")))
    assert fit is not None and fit["frequency"] == pytest.approx(f, abs=0.0015)
    assert fit["slope"] == pytest.approx(d, abs=0.00005)
    assert not clean.iq[:, 1600:6100].any()
    keep = abs(clean.iq[0]) > 0
    assert np.mean(abs(clean.iq[:, keep] - ref[:, keep]) ** 2) < 0.001
    # A very strong but intermittent burst fails the continuity test.
    x[:, : 10 * 192] += line[None, : 10 * 192]
    b = Block(x)
    out, fit = suppress(b)
    assert out is b and fit is None


def test_a_steady_tone_passes_fec_but_fails_the_modulation_gate():
    samples, _ = example("carrier", seed=160)
    phase = [send(x) for x in samples]
    before = join(phase)
    assert before["status"] == "recovered"
    withheld = protect(phase, before)
    assert withheld["status"] == "insufficient modulation"
    assert not withheld["bits"] and not withheld["text"] and not withheld["checks"]["crc12"]
    assert withheld["modulation"]["agreement"] == 0.0
    assert not any(set(r["slots"]) & set("ab") for r in withheld["stations"])
    plx = [pack(expanded(analyze(x)), 4, 4) for x in samples]
    result = decode(plx)
    assert not result["bits"] and result["status"] == "insufficient modulation"
    with pytest.raises(ValueError, match="homogeneous"):
        decode([phase[0], *plx[1:]])


def test_signal_behind_rotating_carrier_through_the_shipping_path():
    samples, word = example("jammed")
    encoded = [encode(x, "field-test", x.tag) for x in samples]
    assert all(removed and len(p) == 8192 for p, removed in encoded)
    result = decode([p for p, _ in encoded])
    assert result["bits"] == word and result["modulation"]["passed"]
    assert result["checks"]["bytes"] == 57344
