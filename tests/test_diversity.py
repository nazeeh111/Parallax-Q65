"""Compare the frequency guarantee against explicit adversarial deletions."""

from itertools import combinations, product

import numpy as np
import pytest

from parallax.samples import RATE, Block, N
from resilience.evidence import _withhold, certificate, residuals
from resilience.notch import TIME, clean, remove, ridge


def test_every_set_of_erasures_and_every_station_can_differ():
    rng = np.random.default_rng(6002)
    y = np.array([0, 3, 1, 2, 1, 0, 3])
    values = rng.normal(size=(3, len(y), 4))
    values[0, 2] = 0
    a = values[:, :, y]
    worst, sd = residuals(a, y, alphabet=4)
    n = len(y)
    for q in range(5):
        subsets = [s for k in range(q + 1) for s in combinations(range(4), k)]
        observed = []
        for matrix in a:
            gains = []
            for s in subsets:
                b = matrix.copy()
                b[:, np.isin(y, s)] = 0
                gains.append(np.trace(b) - b.sum() / n)
            observed.append(gains)
        np.testing.assert_allclose(worst[:, q], np.min(observed, axis=1), atol=1e-12)
        brute = min(sum(v) for v in product(*observed))
        assert worst[:, q].sum() == pytest.approx(brute, abs=1e-12)
    # Compute the joint scale by enumerating actual slot permutations.
    from itertools import permutations

    sums = [np.sum(a[:, np.arange(n), perm]) for perm in permutations(range(n))]
    assert sd[-1] == pytest.approx(np.std(sums), abs=1e-12)


def test_clustered_interference_cannot_explain_a_certified_order():
    rng = np.random.default_rng(71012)
    y = np.arange(63)
    noise = np.zeros((7, 63, 64))
    # Deliberately support different sets of three apparent symbols at each radio.
    for radio, x in enumerate(noise):
        selected = np.arange(3) + radio * 3
        x[selected, selected] = rng.uniform(5, 9, 3)
        x += rng.uniform(0, 3, 64)
    restricted = certificate(noise[:, :, y], y)
    assert not restricted["passed"] and restricted["agreement"] <= 1e-10
    noise[:, np.arange(63), y] += 2.0
    strong = certificate(noise[:, :, y], y)
    assert strong["passed"] and strong["radius"] >= 3 and strong["support"] == 7
    assert not certificate(np.ones((7, 63, 63)), y)["passed"]
    with pytest.raises(ValueError, match="invalid"):
        residuals(noise, y)


def test_noncoherent_filter_follows_a_wobbling_line_and_preserves_gaps():
    rng = np.random.default_rng(4358)
    raw = rng.normal(size=(2, N, 2)).astype("f4").view("c8").reshape(2, N) / np.sqrt(2.0)
    raw = raw.astype("c8")
    raw[:, 7500:10300] = 0
    blank = Block(raw)
    assert ridge(blank) is None
    p = 37.63 * TIME + 0.005 * TIME**2 + 0.65 * np.sin(0.5 * TIME + 0.3)
    line = np.exp(2j * np.pi * p) * np.asarray([0.27, 0.24j])[:, None]
    line[:, 7500:10300] = 0
    x = Block((raw + line).astype("c8"))
    out, tracks = clean(x)
    assert tracks == 1 and not out.iq[:, 7500:10300].any()
    assert np.mean(abs(out.iq - raw) ** 2) < 0.016
    # No information can cross the zero-filled gap in the projection.
    extra = x.iq.copy()
    extra[:, :7000] *= 3
    trial = remove(Block(extra), 37.63, 0.010)
    original = remove(x, 37.63, 0.010)
    np.testing.assert_array_equal(trial.iq[:, 10300:], original.iq[:, 10300:])
    burst = raw.copy()
    burst[:, : 30 * RATE] += line[:, : 30 * RATE]
    assert ridge(Block(burst)) is None


def test_frequency_veto_redacts_waveform_and_map_displays():
    r = {
        "bits": "1" * 77,
        "text": "placeholder",
        "status": "recovered",
        "checks": {"crc12": [0, 0], "reencoded": True},
        "fixed_same": True,
        "stations": [
            {
                "issues": ["gaps", "opposes word"],
                "slots": "p-abd",
                "selected": {},
                "vote": 2,
                "evidence": 4,
            },
            {"posterior": [1, 0, 0, 0], "evidence": 12},
        ],
    }
    _withhold(r)
    assert r["bits"] is None and r["text"] is None and not r["fixed_same"]
    assert not r["checks"]["reencoded"] and r["checks"]["crc12"] is None
    assert r["stations"] == [{"issues": ["gaps"], "slots": "p-ddd", "guided": {}}, {}]
