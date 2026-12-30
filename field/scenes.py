"""Held-out propagation and receiver challenges. Never imported in the workers."""

from __future__ import annotations

import numpy as np

from parallax.catalog import SITES
from parallax.challenge import stream
from parallax.fec import SYNC
from parallax.inject import add_signal, message
from parallax.samples import LEAD, RATE, Block, N

from .corpus import OFFSETS, noise

LEVELS = {
    "noise": None,
    "pilotless": -30,
    "faint": -32,
    "dual": -29,
    "decoy": -30,
    "wide": -30,
    "independent": -29,
    "outlier": -29,
    "split": -25,
    "uncoded": -27,
    "unrelated": -25,
}
PAIRED = 64
TIME = np.arange(N) / RATE - LEAD


def cases():
    for kind in LEVELS:
        for j in range(len(OFFSETS) if kind == "noise" else PAIRED):
            yield kind, j


def identity(kind, j):
    return f"{kind}-{j:03d}"


def expected(seed, kind, j):
    if kind in ("noise", "uncoded", "unrelated", "split"):
        return None
    return message(stream(seed, "hidden:" + str(j)))


def generate(seed, kind, j):
    if kind not in LEVELS:
        raise ValueError("unknown scenario")
    # The two levels in the single-feed pilot outage share all random draws.
    tag = "pilotless" if kind == "faint" else kind
    rng = stream(seed, "channel:" + identity(tag, j))
    order = rng.permutation(len(SITES))
    dt = rng.uniform(-1.48, 1.48)
    freq = rng.uniform(-3.7, 3.7) if kind == "decoy" else rng.uniform(-7.7, 7.7)
    rate = rng.uniform(-0.0095, 0.0095)
    sigma = rng.uniform(0.095, 0.245)
    common = expected(seed, kind, j)
    alt = message(rng)
    if kind == "split":
        common = message(rng)
    if kind == "uncoded":
        common = rng.integers(0, 64, 63)
    frames = []
    truth = []
    for i, o in enumerate(order):
        x = noise(SITES[o], j)
        if kind == "noise":
            frames.append(x)
            continue
        if kind in ("pilotless", "faint", "decoy"):
            x = Block(x.iq[:1].copy())
        t = dt + rng.uniform(-0.083, 0.083)
        f = freq + rng.uniform(-0.145, 0.145)
        v = rate + rng.uniform(-0.0012, 0.0012)
        if kind == "independent":
            t, f, v = rng.uniform([-1.6, -8.0, -0.011], [1.6, 8.0, 0.011])
        truth.append((t, f))
        word = message(rng) if kind == "unrelated" else common
        db = LEVELS[kind] + rng.uniform(-0.75, 0.75)
        if (kind == "outlier" and i == 0) or (kind == "split" and i < 3):
            word = alt
            db = -22.0
        y = add_signal(x, word, db, rng, t, f, v, sigma)
        if kind in ("pilotless", "faint", "dual"):
            # No pilot leakage is introduced. The original noise remains
            # present throughout all 22 would-be sync dwells.
            slots = np.floor((TIME - t) * 0.75).astype(int)
            m = np.isin(slots, SYNC)
            y.iq[:, m] = x.iq[:, m]
        if kind == "decoy":
            # One strong unrelated pilot-only train per radio, with no data.
            off = (-1 if i % 2 else 1) * rng.uniform(5.4, 8.6)
            a = rng.uniform(-1.68, 1.68)
            extra = add_signal(x, alt, -22.5, rng, a, off, 0.0, 0.13)
            keep = np.isin(np.floor((TIME - a) * 0.75).astype(int), SYNC)
            y.iq[:, keep] += extra.iq[:, keep] - x.iq[:, keep]
        if kind == "wide" and i < 3:
            # Three separate outages. The other four recordings stay intact.
            a = int(rng.integers(12, 76))
            y.iq[:, a * RATE : (a + 24) * RATE] = 0
        frames.append(y)
    return frames, truth
