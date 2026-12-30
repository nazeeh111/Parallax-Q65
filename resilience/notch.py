"""Detect a narrow persistent power track without assuming coherent phase.

This is a bounded second step after the coherent single-carrier fit. Search
only for sustained energy. No framing or candidate-dependent parameters.
"""

from __future__ import annotations

import numpy as np
from scipy import fft

from parallax.samples import RATE, SECONDS, Block
from parallax.station import standardize

SLOPES = np.arange(-8, 9) * 0.002
FREQUENCIES = np.arange(-480, 481)
CENTERS = np.arange(SECONDS) + 0.5 - 60
SHIFT = np.rint(SLOPES[:, None] * CENTERS * 8).astype(int)
TIME = np.arange(SECONDS * RATE) / RATE - 60
MAX_TRACKS = 2


def ridge(block):
    """Return the strongest persistent track on an eighth-Hz grid."""
    z, live = standardize(block.iq)
    valid = live.reshape(SECONDS, RATE).all(axis=1)
    if valid.sum() < 24:
        return None
    x = z.reshape(len(z), SECONDS, RATE)[:, valid]
    p = np.mean(abs(fft.fft(x, n=8 * RATE, axis=-1)) ** 2, axis=0) / RATE
    t = np.arange(len(p))[:, None]
    best = None
    for slope, move in zip(SLOPES, SHIFT[:, valid], strict=True):
        power = p[t, move[:, None] + FREQUENCIES]
        # A few strong pilot seconds cannot dominate this objective.
        support = (power >= 1.65).mean(axis=0)
        score = np.minimum(power, 5.0).mean(axis=0)
        j = int(np.argmax(score))
        if best is None or score[j] > best[0]:
            best = float(score[j]), float(support[j]), FREQUENCIES[j] / 8, slope
    if best[1] < 0.62:
        return None
    return best[2], best[3]


def remove(block, frequency, slope):
    """Follow the estimated track, filtering each uninterrupted span separately."""
    live = np.all(block.iq != 0, axis=0)
    out = block.iq.copy()
    edges = np.flatnonzero(np.diff(np.r_[False, live, False]))
    for a, b in edges.reshape(-1, 2):
        if b - a < RATE * 2:
            continue
        t = TIME[a:b]
        phasor = np.exp(2j * np.pi * (frequency * t + 0.5 * slope * t**2))
        v = fft.fft(block.iq[:, a:b] * phasor.conj(), axis=-1)
        hz = np.abs(fft.fftfreq(b - a, 1 / RATE))
        weight = np.sin(np.pi / 2 * np.clip((hz - 0.65) / 0.40, 0, 1)) ** 2
        out[:, a:b] = fft.ifft(v * weight, axis=-1) * phasor
    return Block(out)


def clean(block):
    """No work or model parameters are requested back from the hub."""
    for j in range(MAX_TRACKS):
        track = ridge(block)
        if track is None:
            return block, j
        block = remove(block, *track)
    return block, MAX_TRACKS
