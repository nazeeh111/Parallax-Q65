"""Project out at most one sustained coherent chirp at a station.

Use the entire observed passband. No symbols, codeword alphabet, pilot times,
or expected payload enter this fit. A separate duty-cycle check protects
intermittent pilots and short valid tone runs.
"""

from __future__ import annotations

import numpy as np
from scipy import fft
from scipy.optimize import minimize

from parallax.samples import RATE, Block, N
from parallax.station import standardize

T = np.arange(N, dtype=float) / RATE - 60
SHAPE = np.array([T / 60, 0.5 * (T / 60) ** 2])
RATES = np.arange(-12, 13) * 0.001
PHASE = np.exp(-1j * np.pi * RATES[:, None] * T**2).astype("c8")
BINS = fft.fftfreq(2 * N, 1 / RATE)
MIN_POWER = 55.0
CONTINUITY = 0.70


def _top(z, phases, keep):
    power = None
    for channel in z:
        spectrum = fft.fft(phases * channel[None], n=2 * N, axis=1, overwrite_x=True)
        energy = spectrum.real**2 + spectrum.imag**2
        if power is None:
            power = energy
        else:
            power += energy
    loc = np.where(keep, power, -np.inf)
    i, j = np.unravel_index(np.argmax(loc), loc.shape)
    return int(i), float(BINS[j]), float(power[i, j])


def _refine(z, f, s):
    """Fit dimensionless end-of-window phase with an analytic gradient."""
    base = z * np.exp(-2j * np.pi * (f * T + 0.5 * s * T**2))

    def objective(p):
        e = np.exp(-2j * np.pi * (p[0] * SHAPE[0] + p[1] * SHAPE[1]))
        rotated = base * e[None]
        amp = rotated.sum(axis=1)
        derivative = (-2j * np.pi) * (rotated @ SHAPE.T)
        divisor = float(N) ** 2
        return -float(np.vdot(amp, amp).real) / divisor, -2.0 * (
            amp.conj() @ derivative
        ).real / divisor

    result = minimize(
        objective,
        [0.0, 0.0],
        method="L-BFGS-B",
        jac=True,
        bounds=[(-0.6, 0.6), (-1.2, 1.2)],
        options={"maxiter": 12, "maxfun": 24, "gtol": 1.0e-9, "ftol": 1.0e-13},
    )
    if not np.isfinite(result.x).all():
        raise ValueError("invalid coherent fit")
    return f + result.x[0] / 60, s + result.x[1] / 3600


def suppress(block):
    """Return one cleaned Block and a local-only receipt, unchanged if no line."""
    z, live = standardize(block.iq)
    n = int(live.sum())
    i, f, p = _top(z, PHASE, abs(BINS) <= 61)
    if p / n < MIN_POWER:
        return block, None
    slopes = RATES[i] + np.arange(-5, 6) * 0.0002
    shifts = np.exp(-1j * np.pi * slopes[:, None] * T**2).astype("c8")
    i, f, _ = _top(z, shifts, abs(BINS - f) <= 0.065)
    f, s = _refine(z, f, float(slopes[i]))
    phasor = np.exp(2j * np.pi * (f * T + 0.5 * s * T**2))
    rotated = z * phasor.conj()
    mean = rotated.sum(axis=1) / n
    magnitude = np.linalg.norm(mean)
    power = n * magnitude**2
    if power < MIN_POWER:
        return block, None
    chunks = rotated.reshape(len(z), -1, RATE).sum(axis=-1) / np.sqrt(RATE)
    ok = live.reshape(-1, RATE).all(axis=1)
    along = (mean.conj() @ chunks[:, ok]).real / magnitude
    if len(along) < 16 or np.mean(along > 0.35) < CONTINUITY:
        return block, None
    # Subtract in the original feed coordinates. Preserve every input gap.
    amplitude = (block.iq[:, live] @ phasor[live].conj()) / n
    iq = block.iq.copy()
    iq[:, live] -= amplitude[:, None] * phasor[None, live]
    receipt = {
        "frequency": float(f),
        "slope": float(s),
        "power": float(power),
        "active": float(np.mean(along > 0.35)),
    }
    return Block(iq), receipt
