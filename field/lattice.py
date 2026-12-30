"""Acquire a common *unknown* tone pattern without the synchronization carrier.

A regular 64-FSK alphabet makes a carrier shift by a whole tone almost invisible
before decoding. Profile the continuous parameters first, then let Q65 resolve
the integer shifts. Nothing from this proposal score is added to a word score.
"""

from __future__ import annotations

import numpy as np
from scipy import fft

from parallax.fec import DATA
from parallax.samples import LEAD, MIDDLE, NS, RATE
from parallax.station import State

from .radio import FREQ, LAGS, MOVE, STEP, Peak, at

STRIDE = 8  # 1.50 Hz / 0.1875 Hz
EDGE = 56
WIDE = np.arange(-EDGE, 64 * STRIDE + EDGE + 1) - int(MIDDLE / STEP)
LOC = MOVE[:, DATA, None] + FREQ + EDGE
D = np.arange(63)
POSITIONS = (
    LEAD * RATE + LAGS[:, None, None] * (RATE // 6) + DATA[None, :, None] * NS + np.arange(NS)
)
TONES = STRIDE * np.arange(1, 65)


def volume(packet):
    """A pilot-independent table of symbol evidence for each possible lag."""
    z, live = packet.bank.z, packet.bank.live
    out = np.empty((len(LAGS), 63, len(WIDE)), dtype="f4")
    for i, idx in enumerate(POSITIONS):
        ok = live[idx].all(axis=1)
        power = abs(fft.fft(z[:, idx], n=4 * NS, axis=-1)[:, :, WIDE]) ** 2 / NS
        # Approximate marginal over polarization. Cap impulses and persistent
        # lines since they otherwise create spurious time-independent ridges.
        p = power.mean(axis=0)
        if ok.sum() >= 8:
            level = np.median(p[ok], axis=0)
            p /= np.maximum(1.0, level / 1.78)
        out[i] = np.minimum(9.0, p * (0.64 if len(z) == 1 else 0.85)) * ok[:, None]
    return out


def _free_energy(a):
    """Compute all 97 carrier hypotheses via eight interleaved prefix sums."""
    # Split the 64-tone support into a fixed interior and two movable
    # edges. Use only additions, since subtracting a saturated line from
    # a large prefix sum can wipe out the entire desired subband.
    t, k, n = a.shape
    v = np.zeros((t, k, n + 7 - STRIDE), dtype="f8")
    # Each entry is in [0, 9] per station with at most sixteen stations.
    np.exp(a[:, :, STRIDE:], dtype="f8", out=v[:, :, : n - STRIDE])
    v = v.reshape(t, k, -1, STRIDE)
    margin = 2 * EDGE // STRIDE
    fixed = v[:, :, margin:64].sum(axis=2, keepdims=True)
    left = np.zeros((t, k, margin + 1, STRIDE))
    right = np.zeros_like(left)
    left[:, :, :margin] = v[:, :, :margin][:, :, ::-1].cumsum(axis=2)[:, :, ::-1]
    right[:, :, 1:] = v[:, :, 64:].cumsum(axis=2)
    spans = (fixed + left + right).reshape(t, k, -1)
    log_mean = np.log(spans[:, :, : 2 * EDGE + 1] / 64.0)
    return log_mean[:, D[None, :, None], LOC].sum(axis=2)


def prepare(packets):
    blocks = [volume(p) for p in packets]
    return blocks, [_free_energy(b) for b in blocks]


def peaks(blocks, singles, n=2):
    # Log overlap of independent, normalized tone distributions. This is a
    # localization statistic only. Use each station once, including in H0.
    if len(blocks) == 1:
        # One station has no peer evidence. Use marginal energy for the
        # single-dish comparator, keeping the same carrier alias budget.
        surface = singles[0].copy()
    else:
        surface = _free_energy(np.sum(blocks, axis=0)) - np.sum(singles, axis=0)
    out = []
    for _ in range(n):
        t, r, f = np.unravel_index(int(np.argmax(surface)), surface.shape)
        out.append(at(surface, (t, r, f)))
        # Suppress all the integer aliases of this fractional peak together.
        circular = abs((np.arange(len(FREQ)) - f + 4) % 8 - 4)
        surface[max(0, t - 2) : t + 3, max(0, r - 1) : r + 2, circular <= 2] = -np.inf
    return out


def aliases(peaks):
    seen = set()
    for ref in peaks:
        for f in FREQ:
            if (f - ref.bin) % STRIDE:
                continue
            p = Peak(ref.tick, ref.rate, int(f), 0.0)
            if p.key not in seen:
                seen.add(p.key)
                yield p


def tracks(blocks, singles, n=2):
    refs = peaks(blocks, singles, n)
    paths = list(aliases(refs))
    states = []
    for b in blocks:
        view = []
        for p in paths:
            pos = LOC[p.rate + 2, :, p.bin + 48, None] + TONES
            a = b[p.tick + 12, D[:, None], pos]
            a -= a.max(axis=1, keepdims=True)
            view.append(State(p.dt, p.hz, p.drift, 2, 0.0, 2.0, 0.0, 0.5, a))
        states.append(view)
    combined = [
        ("data lattice", np.sum([s[i].ll for s in states], axis=0)) for i in range(len(paths))
    ]
    return refs, states, combined
