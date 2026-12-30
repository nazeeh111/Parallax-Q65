"""Trial generation for the follow-up interference study, never in workers."""

from __future__ import annotations

import numpy as np

from parallax.catalog import SITES
from parallax.challenge import stream
from parallax.fec import SYNC
from parallax.inject import add_signal, message
from parallax.samples import LEAD, NS, RATE, Block, N

from .bands import read

COUNT = 96
KINDS = ("blank", "fixed", "sweep", "flutter", "clean", "mixed", "outage")
SIGNALS = ("clean", "mixed", "outage")
T = np.arange(N) / RATE - 60.0


def cases():
    for kind in KINDS:
        for j in range(144 if kind == "blank" else COUNT):
            yield kind, j


def expected(seed, kind, j):
    return message(stream(seed, f"modulation-word:{j}")) if kind in SIGNALS else None


def _tone(x, rng, frequency, rate, energy, flutter):
    mask = (x.iq != 0).all(axis=0)
    rms = np.sqrt(np.median(abs(x.iq[:, mask]) ** 2, axis=1) / np.log(2.0))
    phase = rng.uniform(-0.5, 0.5, len(rms))
    t = frequency * T + 0.5 * rate * T**2
    if flutter:
        # A narrow moving contaminant, intentionally outside the model
        # fitted by the single coherent-chirp canceller.
        t += rng.uniform(0.38, 0.68) * np.sin(
            2 * np.pi * (rng.uniform(0.038, 0.082) * T + rng.random())
        )
    wave = np.exp(2j * np.pi * (t[None] + phase[:, None]))
    return Block((x.iq + mask * (rms * np.sqrt(energy / NS))[:, None] * wave).astype("c8"))


def make(seed, kind, j):
    rng = stream(seed, f"modulation-scene:{j}")
    noise = [read(SITES[i], j) for i in rng.permutation(len(SITES))]
    if kind == "blank":
        return noise
    if kind == "outage":
        noise = [Block(x.iq[:1].copy()) for x in noise]
    nominal = rng.uniform([-0.26, -0.46, -0.003], [0.26, 0.46, 0.003])
    sigma = rng.uniform(0.1, 0.27)
    word = expected(seed, kind, j)
    if word is not None:
        signal = []
        for x in noise:
            t, f, s = nominal + rng.uniform([-0.08, -0.135, -0.001], [0.08, 0.135, 0.001])
            power = (-29.5 if kind == "outage" else -30.0) + rng.uniform(-0.75, 0.75)
            y = add_signal(x, word, power, rng, t, f, s, sigma)
            if kind == "outage":
                slots = np.floor(0.75 * (T + 60 - LEAD - t))
                pilots = np.isin(slots, SYNC)
                y.iq[:, pilots] = x.iq[:, pilots]
            signal.append(y)
        if kind == "clean":
            return signal
    else:
        signal = noise
    r = stream(seed, f"modulation-carrier:{j}")
    # Paired sweep and mixed cases get exactly the same contaminant.
    base = r.uniform(-48.75, -47.25) if not j % 2 else r.uniform(-46.0, 49.0)
    slope = r.uniform(-0.0105, 0.0105)
    power = np.exp(r.uniform(np.log(5.0), np.log(26.0)))
    out = []
    for x, y in zip(noise, signal, strict=True):
        f = base + r.uniform(-0.12, 0.12)
        d = slope + r.uniform(-0.00065, 0.00065)
        p = power * r.uniform(0.85, 1.15)
        if kind == "fixed":
            f, d, p = -47.82, 0.0, 12.0
        added = _tone(x, r, f, d, p, kind == "flutter")
        out.append(added if y is x else Block((y.iq + (added.iq - x.iq)).astype("c8")))
    return out
