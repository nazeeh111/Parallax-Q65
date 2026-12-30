"""Blind challenge builder. Never imported in the scoring process."""

from __future__ import annotations

import hashlib

import numpy as np

from .catalog import EPOCHS, SITES
from .corpus import read
from .inject import message, scene
from .samples import MIDDLE, NS, RATE, Block, N


def stream(secret, label):
    seed = hashlib.sha256(secret + b"|" + label.encode("ascii")).digest()
    return np.random.Generator(np.random.PCG64(int.from_bytes(seed, "big")))


def hidden(secret, case):
    """Paired levels share noise, fading, alignment and truth within a replicate."""
    return message(stream(secret, f"payload:{case.index}"))


def _add_cw(x, rng):
    live = np.all(x.iq != 0, axis=0)
    power = np.median(abs(x.iq[:, live]) ** 2, axis=1) / np.log(2.0)
    phase = rng.uniform(-np.pi, np.pi, len(power))[:, None]
    t = np.arange(N) / RATE
    z = np.sqrt(power[:, None] * 12.0 / NS) * np.exp(
        1j * (phase + 2 * np.pi * (-MIDDLE + 0.18) * t)
    )
    return Block((x.iq + live * z).astype("c8"))


def prepare_case(secret, case):
    """Keep file names and station identities in the evaluator."""
    rng = stream(secret, f"{case.kind}:{case.index}")
    if case.kind == "archive":
        rng = stream(b"catalogue", case.key)
    truth = hidden(secret, case) if case.kind == "inject" else None
    uncoded = rng.integers(0, 64, size=63) if case.kind == "uncoded" else None
    permutation = list(rng.permutation(len(SITES)))
    order = [SITES[i] for i in permutation]
    frames = []
    for ep in EPOCHS:
        blocks = [
            read("echo" if case.kind == "archive" else "off", ep, site, case.band)
            for site in SITES
        ]
        if case.kind == "inject":
            blocks = scene(blocks, truth, case.db, rng, stress=bool(case.index % 2))
        elif case.kind == "uncoded":
            blocks = scene(blocks, uncoded, -28, rng, stress=False)
        elif case.kind == "line":
            blocks = [_add_cw(b, rng) for b in blocks]
        frames.append([blocks[i] for i in permutation])
    return frames, order, truth
