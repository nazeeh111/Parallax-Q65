"""Exercise numeric interchange, source pairing and an independent RF tone."""

import json
from dataclasses import replace

import numpy as np
import pytest

from field.sigmf import (
    Pass,
    _meta,
    _project,
    discover,
    observation_tag,
    read_station,
    resolve_track,
)
from parallax.samples import RATE, N


def write(tmp, name, x, fmt, fs=192, channels=1, **extras):
    p = tmp / (name + ".sigmf-meta")
    stamp = "2026-01-01T00:00:00Z"
    doc = {
        "global": {
            "core:version": "1.2.0",
            "core:sample_rate": fs,
            "core:datatype": fmt,
            "core:num_channels": channels,
            "core:author": "do not send",
        },
        "captures": [
            {"core:frequency": 1420000000, "core:datetime": stamp, "core:sample_start": 0}
        ],
        "annotations": [],
    }
    doc["global"].update(extras)
    p.write_text(json.dumps(doc))
    x.tofile(p.with_suffix(".sigmf-data"))
    return p


@pytest.mark.parametrize("fs", [160, 192, 225, 997, 12000, 250000])
def test_tone_through_whole_sample_and_fractional_mixer(fs):
    t = Pass(3.0, -48.0 if fs < 1200 else 1000.0, -0.031, 0.00025)
    n = fs * 7
    x = np.arange(n) / fs - 3.0
    phase = (t.tone + 15.0) * x + 0.5 * t.drift * x * x + t.curvature * x**3 / 6
    source = np.exp(2j * np.pi * phase).astype("c8").view("f4").reshape(n, 1, 2)
    out = _project(source, fs, [], t)[0]
    ix = slice(RATE, 6 * RATE)
    expect = np.exp(2j * np.pi * (-48 + 15) * (np.arange(N) / RATE - 3.0))[ix]
    assert np.max(abs(out[ix] / np.sqrt(fs / RATE) - expect)) < 0.002
    assert not out[7 * RATE :].any()
    inverted = (
        _project(
            source,
            fs,
            [],
            replace(
                t, tone=-t.tone - 30.0, drift=-t.drift, curvature=-t.curvature, inverted=True
            ),
        )[0]
        if fs >= 12000
        else None
    )
    if inverted is not None:
        assert np.max(abs(inverted[ix] / np.sqrt(fs / RATE) - expect)) < 0.002


@pytest.mark.parametrize(
    "name,dtype",
    [
        ("ci8", "i1"),
        ("cu8", "u1"),
        ("ci16_le", "<i2"),
        ("ci16_be", ">i2"),
        ("ci32_le", "<i4"),
        ("ci32_be", ">i4"),
        ("cf32_le", "<f4"),
        ("cf32_be", ">f4"),
        ("cf64_le", "<f8"),
        ("cf64_be", ">f8"),
    ],
)
def test_numeric_conversions(tmp_path, name, dtype):
    rng = np.random.default_rng(48)
    values = rng.integers(-39, 40, size=(5 * RATE, 1, 2))
    x = (values + (128 if name == "cu8" else 0)).astype(dtype)
    path = write(tmp_path, "r", x, name)
    y = read_station([path]).iq
    ref = values.astype("f4") + (0.5 if name == "cu8" else 0.0)
    np.testing.assert_allclose(y, _project(ref, RATE, [], Pass()), atol=1.0e-4)
    assert np.array_equal(y, read_station([path.with_suffix(".sigmf-data")]).iq)
    assert not y[:, 5 * RATE :].any()


def test_pairing_clock_and_tracking(tmp_path):
    rng = np.random.default_rng(813)
    v = rng.normal(size=(7 * RATE, 2, 2)).astype("<f4")
    first = write(tmp_path, "a.chan0", v[:, 0], "cf32_le")
    second = write(tmp_path, "a.chan1", v[:, 1], "cf32_le")
    pair = write(tmp_path, "b", v, "cf32_le", channels=2)
    assert discover(tmp_path) == [[first, second], [pair]]
    assert (
        observation_tag([first, second])
        == observation_tag([pair])
        == observation_tag([second, first])
    )
    assert read_station([pair]).iq.shape == (2, N)
    assert resolve_track([pair], Pass(), "2026-01-01T00:00:04.5Z", 1419999952) == Pass(4.5, -48)
    with pytest.raises(ValueError, match="twice"):
        observation_tag([first, first])
    doc = json.loads(second.read_text())
    doc["captures"][0]["core:datetime"] = "2026-01-01T00:00:03Z"
    second.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="disagree"):
        read_station([first, second])


def test_reject_malformed_or_unsafe_pairs(tmp_path):
    v = np.arange(2000, dtype="<i2")
    with pytest.raises(ValueError, match="unsupported|complex"):
        _meta(write(tmp_path, "bad", v, "ri16_le"))
    with pytest.raises(ValueError, match="partial"):
        _meta(write(tmp_path, "truncated", v[:-1], "ci16_le"))
    with pytest.raises(ValueError, match="eligible"):
        _meta(write(tmp_path, "tx", v, "ci16_le"))
    with pytest.raises(ValueError, match="external"):
        _meta(write(tmp_path, "elsewhere", v, "ci16_le", **{"core:dataset": "../../custom"}))
    with pytest.raises(ValueError, match="edge"):
        read_station([write(tmp_path, "edge", v, "ci16_le")], Pass(tone=100.0))


def test_cli_negative_scientific_notation():
    from field.commands import parse

    cfg = parse(
        [
            "pack",
            "recording.sigmf-meta",
            "-o",
            "new.phq",
            "--event",
            "x",
            "--drift",
            "-6e-3",
            "--curvature",
            "-2.33e-05",
            "--tone-hz",
            "-4.8E+1",
        ]
    )
    assert (cfg.drift, cfg.curvature, cfg.tone_hz) == (-0.006, -0.0000233, -48)
    with pytest.raises(SystemExit):
        parse(["check", "recordings", "--drift", "--start", "1"])
