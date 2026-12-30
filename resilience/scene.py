"""Evaluator only. Generate the time-disjoint, partially paired frequency trials."""

from __future__ import annotations

import numpy as np

from interference.scene import _tone
from parallax.catalog import SITES
from parallax.challenge import stream
from parallax.fec import SYNC
from parallax.inject import add_signal, message
from parallax.samples import LEAD, NS, RATE, Block, N

from .bank import read

SIZES = {
    "blank": 299,
    "flutter": 299,
    "clean": 64,
    "mixed": 64,
    "outage": 64,
    "twin": 32,
    "wander": 32,
    "dual": 32,
    "split": 32,
    "uncoded": 32,
}
SIGNALS = {"clean", "mixed", "outage", "dual"}
TIME = np.arange(N) / RATE


def cases():
    return [(kind, j) for kind, size in SIZES.items() for j in range(size)]


def expected(seed, kind, j):
    if kind in SIGNALS:
        return message(stream(seed, f"erasure-test:{j}"))
    return None


def burst(x, rng, carrier, drift, power):
    """A different contaminant with random frequency knots and interruptions."""
    hz = carrier + drift * (TIME - 60)
    hz += np.interp(TIME, np.arange(0, 121, 10), rng.uniform(-1.2, 1.2, 13))
    gate = rng.random(12) < 0.80
    rms = np.sqrt(np.median(abs(x.iq) ** 2, axis=1) / np.log(2))
    phase = np.cumsum(hz) / RATE + rng.random()
    tone = np.exp(2j * np.pi * phase) * gate[(TIME // 10).astype(int)]
    return Block((x.iq + (rms * np.sqrt(power / NS))[:, None] * tone).astype("c8"))


def carrier(seed, j, noise, kind):
    r = stream(seed, f"moving-line:{j}")
    freq = r.uniform(-48.75, -47.25) if j % 2 == 0 else r.uniform(-46, 49)
    drift = r.uniform(-0.0105, 0.0105)
    strength = np.exp(r.uniform(np.log(5.0), np.log(26.0)))
    wave = []
    for x in noise:
        f = freq + r.uniform(-0.12, 0.12)
        d = drift + r.uniform(-0.00065, 0.00065)
        p = strength * r.uniform(0.85, 1.15)
        if kind == "wander":
            y = burst(x, r, f, d, p)
        else:
            y = _tone(x, r, f, d, p, True)
        wave.append(y)
    if kind in ("twin", "dual"):
        # Two simultaneous, independently modulated narrow interferers.
        second = freq + 27.75 if freq < 0 else freq - 27.75
        for i, (x, y) in enumerate(zip(noise, wave, strict=True)):
            extra = _tone(
                x,
                r,
                second + r.uniform(-0.15, 0.15),
                r.uniform(-0.013, 0.013),
                np.exp(r.uniform(np.log(4), np.log(18))),
                True,
            )
            wave[i] = Block((y.iq + (extra.iq - x.iq)).astype("c8"))
    return wave


def make(seed, kind, j):
    order = stream(seed, f"ordering:{j}").permutation(len(SITES))
    noise = [read(SITES[i], j, kind == "dual") for i in order]
    if kind == "blank":
        return noise
    if kind in ("flutter", "twin", "wander"):
        return carrier(seed, j, noise, kind)
    rng = stream(seed, f"channel:{j}")
    nominal = rng.uniform([-0.54, -1.80, -0.0045], [0.54, 1.80, 0.0045])
    sigma = rng.uniform(0.10, 0.22)
    target = expected(seed, kind, j)
    db = -32.0
    if kind == "split":
        db = -24.0
        target = message(rng)
        other = message(rng)
    elif kind == "uncoded":
        db = -26.0
        target = rng.integers(0, 64, 63, dtype=np.int32)
    elif kind == "dual":
        db = -29.0
    signal = []
    for i, x in enumerate(noise):
        dt, df, s = nominal + rng.uniform([-0.08, -0.12, -0.00085], [0.08, 0.12, 0.00085])
        word = other if kind == "split" and i < 3 else target
        y = add_signal(x, word, db + rng.uniform(-0.75, 0.75), rng, dt, df, s, sigma)
        if kind == "outage":
            pilots = np.isin(np.floor(0.75 * (TIME - LEAD - dt)), SYNC)
            y.iq[:, pilots] = x.iq[:, pilots]
        signal.append(y)
    if kind in ("clean", "uncoded", "split"):
        return signal
    line = carrier(seed, j, noise, kind)
    return [
        Block((z.iq + (y.iq - x.iq)).astype("c8"))
        for x, y, z in zip(noise, line, signal, strict=True)
    ]
