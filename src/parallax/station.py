"""Pilot-only acquisition and local non-coherent likelihood construction.

There is no site, message, wall clock, file, or answer input to analyze().
Each alternate state is a mutually exclusive explanation of the SAME data.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import fft

from .fec import DATA, SYNC
from .samples import LEAD, MIDDLE, NS, RATE, Block

OS = 4
BIN = RATE / (NS * OS)
CLOCK = np.arange(-5, 6) * 32
NU = np.arange(-12, 13)
DRIFT = np.array([0, 2, -2])  # frequency excursion from midpoint to edge, bins
K = (np.arange(85) - 42) / 42
J = np.rint(DRIFT[:, None] * K).astype(int)
DF = NU[None, :, None] + J[:, None, :]
# Power at orthogonal projection bins (center plus two neighbours).
# Broad and narrow spectra are alternative channel models.
KERNEL = np.array([[0.035, 0.93, 0.035], [0.255, 0.49, 0.255]], dtype="f4")
SUB = np.array([-OS, 0, OS])
NOM = (len(CLOCK) // 2, 0, len(NU) // 2)
EPS = 1e-8


@dataclass(frozen=True)
class State:
    lag: float
    hz: float
    rate: float
    width: int
    pilot: float
    rho: float
    weight: float
    corr: float
    # Approximate relative log probabilities, best symbol set to zero.
    ll: np.ndarray

    def info(self):
        return {k: round(float(v), 6) for k, v in vars(self).items() if k != "ll"}


@dataclass(frozen=True)
class Report:
    tag: bytes
    nlive: int
    npilot: int
    states: tuple[State, ...]


@dataclass(frozen=True)
class Local:
    report: Report
    nominal: State
    power: np.ndarray
    # Per-grid pilot log weights for centralized baselines and diagnostics.
    surface: np.ndarray
    candidates: tuple[State, ...]
    raw: "Spectra" = field(repr=False, compare=False)


def standardize(x):
    """Blank missing samples consistently, soft-limit impulses and whiten feeds."""
    mask = np.all(x != 0, axis=0)
    if mask.sum() < NS * 4:
        raise ValueError("insufficient usable samples")
    z = x.copy()
    z[:, ~mask] = 0
    scale = np.sqrt(np.median(np.abs(z[:, mask]) ** 2, axis=1) / np.log(2.0))
    if np.any(scale <= 0):
        raise ValueError("empty channel")
    z /= scale[:, None]
    z /= np.maximum(1.0, np.abs(z) / 4.0)
    if len(z) == 2:
        co = (z @ z.conj().T) / mask.sum()
        a, u = np.linalg.eigh(co)
        if a[0] < a[-1] * 1.0e-4:
            raise ValueError("degenerate dual-polarization observation")
        z = ((u * (a**-0.5)) @ u.conj().T) @ z
    # Robust noise density in +/-60 Hz, avoiding the channelizer edges.
    v = z.reshape(len(z), -1, NS)
    usable = mask.reshape(-1, NS).all(axis=1)
    bins = np.arange(-80, 81)
    spec = fft.fft(v[:, usable], axis=-1, norm="ortho")[:, :, bins]
    scale = np.sqrt(np.median(abs(spec) ** 2, axis=(1, 2)) / np.log(2.0))
    if not np.isfinite(scale).all() or np.min(scale) < 1.0e-6:
        raise ValueError("invalid noise reference")
    return np.ascontiguousarray(z / scale[:, None], dtype="c8"), mask


def _principal(a, b, c):
    """Top eigenvalue and projector of [[a,c],[c*,b]]."""
    d = np.sqrt(np.maximum(0, (a - b) ** 2 + 4 * abs(c) ** 2))
    return (a + b + d) * 0.5, 0.5 + 0.5 * (a - b) / np.maximum(d, EPS), c / np.maximum(d, EPS)


def _carrier_floor(z, mask):
    """Persistent-tone guard. Measure the sync bin far from any pilot.

    Use only interior data dwells with data neighbours at nominal timing.
    This is a nuisance estimate for acquisition, never another likelihood.
    """
    quiet = DATA[np.isin(DATA - 1, DATA) & np.isin(DATA + 1, DATA)]
    pos = LEAD * RATE + quiet[:, None] * NS + np.arange(NS)
    good = mask[pos].all(axis=1)
    if good.sum() < 5:
        return 1.0
    spec = fft.fft(z[:, pos[good]], n=OS * NS, axis=-1) / np.float32(np.sqrt(NS))
    ix = DF[:, :, quiet[good], None] - int(MIDDLE / BIN) + SUB
    data = spec[:, np.arange(good.sum())[None, None, :, None], ix]
    # Bias the estimate down by 2 standard errors to avoid penalizing weak
    # carriers on ordinary noise. A persistent line raises the noise floor.
    off = np.minimum(abs(data) ** 2, 30).mean(axis=(0, 3))
    return np.maximum(1.0, off - 2.0 / np.sqrt(good.sum() * len(z)))


def _pilot_stats(z, mask):
    pos = LEAD * RATE + CLOCK[:, None, None] + SYNC[None, :, None] * NS + np.arange(NS)
    good = mask[pos].all(axis=2)
    n = good.sum(axis=1)
    if n.max() < 4:
        raise ValueError("insufficient synchronization coverage")
    win = z[:, pos] * good[None, :, :, None]
    # Time, channel, symbol, bin. Reuse a zero-padded FFT for all residuals.
    spec = fft.fft(win, n=OS * NS, axis=-1) / np.float32(np.sqrt(NS))
    ix = DF[:, :, SYNC, None] - int(MIDDLE / BIN) + SUB
    a = spec[0, :, np.arange(len(SYNC))[None, None, :, None], ix].transpose(4, 0, 1, 2, 3)

    # axes: time, drift, offset, pilot, neighbouring orthogonal bin
    def power(arr):
        return np.minimum(abs(arr) ** 2, 30).sum(axis=3) / np.maximum(1, n[:, None, None, None])

    p0 = power(a)
    if len(z) == 2:
        b = spec[1, :, np.arange(len(SYNC))[None, None, :, None], ix].transpose(4, 0, 1, 2, 3)
        p1 = power(b)
        cross = (a * b.conj() * np.minimum(1, 30.0 / np.maximum(abs(a) * abs(b), EPS))).sum(
            axis=3
        ) / np.maximum(1, n[:, None, None, None])
        cross *= np.minimum(1, np.sqrt(p0 * p1) / np.maximum(abs(cross), EPS))
    else:
        p1 = p0 * 0
        cross = p1.astype(complex)
    floor = _carrier_floor(z, mask)

    def blur(q):
        y = q / floor
        return (
            y[..., 1, None] * KERNEL[:, 1] + (y[..., 0, None] + y[..., 2, None]) * KERNEL[:, 0]
        )

    eig, mix, ph = _principal(*map(blur, (p0, p1, cross)))
    fvar = (KERNEL**2).sum(axis=-1)
    # The gamma shape approximation matches mean and variance under white noise.
    # Fixed penalties temper width and polarization selection. Full maxima
    # (including this maximization) are calibrated on off-channel frames.
    delta = np.maximum(eig - 1, 0)
    glr = (delta - np.log1p(delta)) * n[:, None, None, None] / fvar
    glr -= np.log1p(delta * np.sqrt(n[:, None, None, None] / fvar)) * (len(z) - 1)
    glr -= np.array([0.0, 0.55])
    glr[n < 4] = -1.0e6
    prior = -0.5 * (
        (CLOCK[:, None, None] / (RATE * 0.32)) ** 2
        + (DRIFT[None, :, None] / 1.75) ** 2
        + (NU[None, None, :] / 3.8) ** 2
    )
    score = glr + prior[..., None]
    return score, glr, mix, ph, delta / fvar, n


def _offset_candidates(score, cap):
    """Nonmaximal suppression in measured ambiguity coordinates, then a geometry fallback."""
    means = score.max(axis=-1)
    order = np.argsort(-means.ravel(), kind="stable")
    keys = []
    for flat in order:
        i, d, j = np.unravel_index(int(flat), means.shape)
        if all(
            abs(i - r) >= 2 or abs(j - s) >= 3 or (abs(DRIFT[d] - DRIFT[b]) >= 4 and j != s)
            for r, b, s in keys
        ):
            keys.append((i, d, j))
            if len(keys) == cap:
                break
    return keys


def _powers(z, mask, key):
    i, d, j = key
    lo = int(LEAD * RATE + CLOCK[i])
    w = z[:, lo : lo + 85 * NS].reshape(len(z), 85, NS)
    valid = mask[lo : lo + 85 * NS].reshape(85, NS).all(axis=-1)
    # Rotate bin by bin instead of recalculating a full oversampled spectrum.
    f = (NU[j] + J[d, :])[:, None] / OS
    phase = np.exp((-2j * np.pi / NS) * f * np.arange(NS)).astype("c8")
    spec = fft.fft(w * phase, norm="ortho", axis=-1)
    ix = (np.arange(1, 65) * 2 - int(MIDDLE * NS / RATE))[:, None] + np.array([-1, 0, 1])
    x = spec[:, DATA][:, :, ix] * valid[DATA][None, :, None, None]
    return x, valid


def _state(z, mask, key, stats, width=None):
    score, glr, mix, ph, rhos, n = stats
    i, d, j = key
    if width is None:
        width = int(np.argmax(score[key]))
    k = key + (width,)
    x, valid = _powers(z, mask, key)
    # Estimate a receive polarization only from sync symbols. If the spike
    # is weak the orthogonal polarization retains some probability mass.
    sp = np.clip(glr[k], 0.0, 60.0)
    rho = float(np.clip(rhos[k] - (len(z) - 0.5) / np.sqrt(n[i]), 0.16, 10.0))
    p0 = abs(x[0]) ** 2
    if len(z) == 1:
        matched = pooled = p0
    else:
        p1 = abs(x[1]) ** 2
        principal = mix[k] * p0 + (1.0 - mix[k]) * p1 + 2 * np.real(x[0].conj() * x[1] * ph[k])
        confidence = sp / (sp + 3.0)
        pooled = (p0 + p1) * 0.5
        matched = confidence * principal + (1.0 - confidence) * pooled
    # Complex Gaussian fading likelihood ratio up to a row constant.
    # Only orthogonal bins enter each candidate. Masks are whole symbols.
    v = rho * KERNEL[width]
    alpha = v / (1 + v)
    ll = (np.minimum(matched, 32.0) * alpha).sum(axis=2)
    # Null radio-frequency interference can produce nearly static tones.
    # Winsorize persistently contaminated columns via a robust noise estimate.
    if valid[DATA].sum() >= 10:
        q = np.median(pooled[valid[DATA], :, 1], axis=0) / np.log(2.0)
        ll /= np.maximum(1.0, q / 2.7)[None, :]
    ll = ll - ll.max(axis=1, keepdims=True)
    state = State(
        float(CLOCK[i] / RATE),
        float(NU[j] * BIN),
        float(DRIFT[d] * BIN / 56),
        width,
        float(glr[k]),
        rho,
        float(score[k]),
        float(mix[k]),
        ll.astype("f4"),
    )
    return state, pooled[..., 1].astype("f4"), valid


class Spectra:
    """A local cache. Only the full-IQ comparison has access at the server."""

    def __init__(self, block):
        self.z, self.mask = standardize(block.iq)
        self.stats = _pilot_stats(self.z, self.mask)
        self.cache = {}

    def at(self, key):
        if key not in self.cache:
            self.cache[key] = _state(self.z, self.mask, key, self.stats)
        return self.cache[key]


def analyze(block: Block, cap=6):
    if not 2 <= cap <= 12:
        raise ValueError("candidate cap outside design")
    raw = Spectra(block)
    score = raw.stats[0]
    keys = _offset_candidates(score, cap)
    best, power, valid = raw.at(keys[0])
    fallback, _, _ = raw.at(NOM)
    candidates = (best,) + tuple(raw.at(key)[0] for key in keys[1:])
    # When sync is unreliable, reserve the second slot for the ephemeris.
    # Otherwise preserve a separated pilot mode.
    other = candidates[1]
    if keys[0] != NOM and best.pilot < 9 and (abs(best.hz) >= 2 * BIN or abs(best.lag) >= 0.16):
        other = fallback
    report = Report(block.tag, int(valid[DATA].sum()), int(valid[SYNC].sum()), (best, other))
    return Local(report, fallback, power, score.max(axis=-1), candidates, raw)


def mode_key(s):
    return (s.lag, s.hz, s.rate, s.width)


def expanded(local):
    """Spend four bits per tone on four different alignments at the same total cost."""
    anchor = local.nominal
    choices = {}
    for s in (*local.report.states, anchor, *local.candidates):
        choices.setdefault(mode_key(s), s)
    if len(choices) < 4:
        raise ValueError("fewer than four distinct modes")
    r = local.report
    return Report(r.tag, r.nlive, r.npilot, tuple(choices.values())[:4])
