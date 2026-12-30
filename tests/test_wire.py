from dataclasses import replace

import numpy as np
import pytest

from parallax.fusion import _rescore, _stack, combine, receive
from parallax.inject import add_signal, complex_normal, message
from parallax.samples import Block, N
from parallax.station import analyze
from parallax.wire import pack, unpack


def sample(nfeed=2):
    rng = np.random.default_rng(236)
    msg = message(rng)
    raw = Block(complex_normal(rng, (nfeed, N)).astype("c8"))
    signal = add_signal(raw, msg, -24, rng, 1 / 6, -0.75, 0.005, sigma=0.2)
    return msg, analyze(signal)


def test_wire_and_checksum():
    bits, local = sample()
    rep = local.report
    assert abs(rep.states[0].lag - 1 / 6) < 0.2
    assert abs(rep.states[0].hz + 0.75) < 0.25
    for k, octets in [(8, 8192), (4, 4160), (2, 2144), (1, 1136)]:
        b = pack(rep, k)
        assert len(b) == octets
        q = unpack(b)
        assert q.tag == rep.tag and np.isfinite(q.states[0].ll).all()
        if k in (4, 8):
            assert receive([b]).word.bits == bits
        for i in [0, 12, 60, 122, len(b) - 1]:
            altered = bytearray(b)
            altered[i] ^= 1
            with pytest.raises(ValueError):
                unpack(bytes(altered))
        with pytest.raises(ValueError):
            unpack(b[:-1])
    with pytest.raises(ValueError):
        receive([pack(rep), pack(rep, 4)])


def test_alternative_invariance():
    bits, loc = sample(1)
    rep = loc.report
    a = rep.states[0]
    single = replace(rep, states=(a,))
    double = replace(rep, states=(a, a))
    assert combine([single]).word.bits == bits
    assert abs(combine([single]).evidence - combine([double]).evidence) < 0.0001
    other = replace(a, ll=np.zeros_like(a.ll))
    mix = replace(rep, states=(a, other))
    logs, w = _stack([mix])
    val, parts, posterior = _rescore(bits, logs, w)
    assert np.isclose(val, combine([single]).evidence - np.log(2), atol=0.001)
    assert np.isclose(sum(posterior[0]), 1)
    assert len(parts) == 1


def test_silent_and_duplicate_feed():
    with pytest.raises(ValueError):
        analyze(Block(np.zeros((1, N), "c8")))
    with pytest.raises(ValueError):
        Block(np.ones((2, N), "c8"))


def test_extra_modes_overlap_and_resend():
    from parallax.samples import Block, N
    from parallax.station import expanded

    bits, loc = sample()
    raw = pack(expanded(loc), bits=4, count=4)
    assert len(raw) == 8192 and len(unpack(raw).states) == 4
    assert receive([raw]).word.bits == bits
    rng = np.random.default_rng(17)
    x = complex_normal(rng, (2, N)).astype("c8")
    r = analyze(Block(x)).report
    s = analyze(Block(x[:1])).report
    t = analyze(Block(x[::-1])).report
    with pytest.raises(ValueError):
        receive([pack(r), pack(s)])
    with pytest.raises(ValueError):
        receive([pack(r), pack(t)])
    with pytest.raises(ValueError):
        pack(expanded(loc), bits=8, count=4)


def test_persistent_carrier_is_not_sync():
    rng = np.random.default_rng(53)
    x = complex_normal(rng, (2, N)).astype("c8")
    t = np.arange(N) / 192
    # A continuous tone on the pilot channel, 15 times the noise per FFT bin.
    x[0] += np.sqrt(15 / 256) * np.exp(-2j * np.pi * 48 * t)
    loc = analyze(Block(x))
    assert loc.nominal.pilot < 6 and loc.report.states[0].pilot < 14
    assert not receive([pack(loc.report)]).word


def test_exact_site_exclusion():
    from parallax.fusion import _cavity, _mix

    a = np.random.default_rng(10).normal(size=(3, 2, 63, 64)).astype("f4")
    w = np.ones((3, 2)) * 0.5
    m = _mix(a, w)
    saved = []

    def probe(x, iterations):
        saved.append(x.copy())
        return np.ones_like(x) / 64.0

    _cavity(m, a, w, probe)
    for i in range(len(a)):
        np.testing.assert_array_equal(saved[i], np.delete(m, i, axis=0).sum(axis=0))
