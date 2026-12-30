"""Wide, pilot-only acquisition and candidate-specific soft spectra on the CPU."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import fft
from scipy.ndimage import gaussian_filter

from parallax.fec import DATA, SYNC
from parallax.samples import LEAD, MIDDLE, NS, RATE, Block, N
from parallax.station import KERNEL, State, _principal, standardize

# 25 x 5 x 97 = 12125 frequency-time-rate cells. 1/6 s time spacing,
# +/-9 Hz carrier uncertainty. Rate measured relative to the frame midpoint.
LAGS = np.arange(-12, 13)
RATES = np.arange(-2, 3)
FREQ = np.arange(-48, 49)
STEP = RATE / (NS * 4)
SLOPE = STEP / 28
SYMT = (np.arange(85) + 0.5) * 4 / 3 - 56.666666666666664
MOVE = np.rint(RATES[:, None] * SLOPE * SYMT[None] / STEP).astype(int)
I_PILOT = (
    LEAD * RATE + LAGS[:, None, None] * (RATE // 6) + SYNC[None, :, None] * NS + np.arange(NS)
)
QUIET = DATA[np.isin(DATA - 1, DATA) & np.isin(DATA + 1, DATA)]
ZONE = np.arange(-54, 55)
BIN = np.arange(len(ZONE)) - 54 - int(MIDDLE / STEP)
INDEX = MOVE[:, SYNC, None] + FREQ[None, None, :] + 54
T = np.arange(N) / RATE - LEAD
SHAPE = (len(LAGS), len(RATES), len(FREQ))


@dataclass(frozen=True)
class Peak:
    tick: int
    rate: int
    bin: int
    score: float

    @property
    def dt(self):
        return self.tick / 6

    @property
    def hz(self):
        return self.bin * STEP

    @property
    def drift(self):
        return self.rate * SLOPE

    @property
    def key(self):
        return self.tick, self.rate, self.bin

    def json(self):
        return {
            "offset_s": self.dt,
            "frequency_hz": self.hz,
            "drift_hz_s": self.drift,
            "pilot": round(self.score, 4),
        }


def at(table, coord):
    a, b, c = map(int, coord)
    return Peak(a - 12, b - 2, c - 48, float(table[a, b, c]))


def modes(table, n):
    """Select distinct local maxima in the uncertainty volume."""
    tmp = table.copy()
    out = []
    for _ in range(n):
        idx = np.unravel_index(int(np.argmax(tmp)), tmp.shape)
        out.append(at(table, idx))
        t, r, f = idx
        tmp[max(0, t - 2) : t + 3, max(0, r - 1) : r + 2, max(0, f - 3) : f + 4] = -np.inf
    return tuple(out)


def _periodogram(samples):
    return fft.fft(samples, n=4 * NS, axis=-1) / np.float32(np.sqrt(NS))


def search(z, live):
    """Entire hypothesis grid without choosing an individual data tone."""
    ok = live[I_PILOT].all(axis=-1)
    count = ok.sum(axis=1)
    if np.max(count) < 5:
        raise ValueError("too few intact sync intervals for a field search")
    # Reject narrow lines which persist when the synchronization tone should be off.
    ioff = LEAD * RATE + QUIET[:, None] * NS + np.arange(NS)
    ioff = ioff[live[ioff].all(axis=1)]
    if len(ioff) >= 5:
        off = np.minimum(30.0, abs(_periodogram(z[:, ioff])[:, :, BIN]) ** 2).mean(axis=(0, 1))
        base = np.maximum(1.0, off - 1.8 / np.sqrt(len(ioff) * len(z)))
    else:
        base = np.ones(len(BIN))
    spec = _periodogram(z[:, I_PILOT] * ok[None, :, :, None])[..., BIN]
    power = np.minimum(abs(spec) ** 2, 30.0) / np.asarray(base, dtype="f4")
    # The complex off-diagonal of the 2 x 2 covariance captures unknown
    # polarization. A single vote per pilot is used for this acquisition.
    if len(z) == 2:
        phase = spec[0] * spec[1].conj()
        cross = (phase / np.maximum(abs(phase), 1.0e-10)) * np.sqrt(power[0] * power[1])
    table = np.empty(SHAPE, dtype="f4")
    rows = np.arange(len(SYNC))[:, None]
    for j, cols in enumerate(INDEX):
        p = power[0][:, rows, cols].sum(axis=1)
        if len(z) == 2:
            q = power[1][:, rows, cols].sum(axis=1)
            ab = cross[:, rows, cols].sum(axis=1)
            p = _principal(p, q, ab)[0]
        excess = np.maximum(p / np.maximum(1, count[:, None]) - 1, 0)
        score = count[:, None] * (excess - np.log1p(excess))
        if len(z) == 2:
            score -= np.log1p(excess * np.sqrt(count[:, None]))
        table[:, j] = score
    table[count < 5] = -25.0
    return table


def peer_surface(surface):
    # A weak offset cannot dictate an array alignment. Smooth evidence
    # over inter-receiver clock and LO jitter before forming peer messages.
    return (
        np.log(
            gaussian_filter(
                np.exp(np.clip(surface, 0.0, 18.0) * 0.43), (1.1, 0.66, 1.65), mode="nearest"
            )
        )
        / 0.43
    )


def _spectra(z, live, peak):
    start = LEAD * RATE + int(peak.tick) * (RATE // 6)
    pos = slice(start, start + 85 * NS)
    y = z[:, pos].reshape(len(z), 85, NS)
    valid = live[pos].reshape(85, NS).all(axis=1)
    # The residual frequency is defined at the actual candidate midpoint.
    t = np.arange(85 * NS) / RATE - 85 * 2 / 3
    phase = (
        np.exp(-2j * np.pi * (peak.hz * t + 0.5 * peak.drift * t * t))
        .reshape(85, NS)
        .astype("c8")
    )
    spec = fft.fft(y * phase * valid[None, :, None], axis=-1, norm="ortho")
    return spec, valid


def beam(z, live, peak):
    spec, valid = _spectra(z, live, peak)
    bins = -int(MIDDLE * NS / RATE) + np.arange(-1, 2)
    x = spec[:, SYNC][:, :, bins] * np.sqrt([0.17, 0.66, 0.17])
    x = x.reshape(2, -1)
    c = x @ x.conj().T / max(1, valid[SYNC].sum())
    eig, w = np.linalg.eigh(c)
    projection = w[:, -1].conj()
    # A strong pilot in the wrong polarization can throw away the message
    # before the hub sees it. Require compatible energy somewhere among the
    # 64 possible tones. This is a format decision, never a code vote.
    tone = 2 * np.arange(1, 65) - int(MIDDLE * NS / RATE)
    data = np.einsum("c,cij->ij", projection, spec[:, DATA][:, :, tone])
    rho = float(np.clip(0.72 * (eig[-1] - 1.0), 0.4, 6.0))
    unknown = np.exp(np.minimum(30.0, abs(data) ** 2) * (rho / (1.0 + rho))).mean(axis=1)
    compatibility = np.sum(np.log(unknown[valid[DATA]]) - np.log1p(rho))
    projected = np.asarray(projection @ z, dtype="c8")[None, :]
    return projected, float(eig[-1] / max(eig[0], 0.01)), float(compatibility)


def _soft(z, live, peak):
    spec, valid = _spectra(z, live, peak)
    n = max(1, valid[SYNC].sum())
    center = -int(MIDDLE * NS / RATE)
    bins = center + np.arange(-1, 2)
    a = spec[0, SYNC][:, bins]
    p = np.minimum(abs(a) ** 2, 28.0).sum(axis=0) / n
    if len(z) > 1:
        b = spec[1, SYNC][:, bins]
        q = np.minimum(abs(b) ** 2, 28.0).sum(axis=0) / n
        c = np.sum(a * b.conj(), axis=0) / n
        c *= np.minimum(1.0, np.sqrt(p * q) / np.maximum(abs(c), 1.0e-8))
        eq, mix, ph = _principal(KERNEL @ p, KERNEL @ q, KERNEL @ c)
    else:
        eq = KERNEL @ p
        mix = np.ones(2)
        ph = np.zeros(2)
    v = (KERNEL**2).sum(axis=1)
    delta = np.maximum(eq - 1.0, 0.0)
    score = n * (delta - np.log1p(delta)) / v
    score[1] -= 0.65
    width = int(np.argmax(score))
    rho = float(np.clip(delta[width] / v[width] - (len(z) - 0.5) / np.sqrt(n), 0.17, 8.0))
    tone = 2 * np.arange(1, 65)[:, None] + bins
    x = spec[:, DATA][:, :, tone]
    p = abs(x[0]) ** 2
    m = float(mix[width])
    if len(z) == 2:
        q = abs(x[1]) ** 2
        y = m * p + (1 - m) * q + 2 * np.real(x[0].conj() * x[1] * ph[width])
        w = score[width] / (score[width] + 3.0)
        p = w * y + (1.0 - w) * 0.5 * (p + q)
    # Suppress persistent data-frequency interference. Estimate this
    # once per tone within this candidate. An erased row stays constant.
    alive = valid[DATA]
    if alive.sum() >= 8:
        floor = np.median(p[alive, :, 1], axis=0) / np.log(2.0)
        p /= np.maximum(1.0, floor / 2.3)[None, :, None]
    g = rho * KERNEL[width]
    ll = (np.minimum(30.0, p) * (g / (1 + g))).sum(axis=-1)
    ll -= ll.max(axis=1, keepdims=True)
    return (
        State(
            peak.dt, peak.hz, peak.drift, width, peak.score, rho, peak.score, m, ll.astype("f4")
        ),
        int(alive.sum()),
        int(n),
    )


class Bank:
    """One read-only stream and a memoized on-demand ambiguity search."""

    def __init__(self, block: Block):
        self.z, self.live = standardize(block.iq)
        self.grid = search(self.z, self.live)
        self.peers = peer_surface(self.grid)
        self.peaks = modes(self.grid, 6)
        self.memo = {}

    def view(self, peak):
        if peak.key not in self.memo:
            self.memo[peak.key] = _soft(self.z, self.live, peak)
        return self.memo[peak.key]
