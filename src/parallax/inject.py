"""Evaluator only. Generate a continuous-phase Q65 waveform in a real noise band.

All evaluation RNG state and all labels stay in the challenge process. The
receiver API sees exactly the same Block type as in real replay.
"""

from __future__ import annotations

import numpy as np
from scipy import fft

from . import fec
from .samples import LEAD, MIDDLE, NS, RATE, Block, N


def message(rng):
    return f"{int.from_bytes(rng.bytes(10), 'big') >> 3:077b}"


def complex_normal(rng, shape):
    return (rng.standard_normal(shape) + 1j * rng.standard_normal(shape)) / np.sqrt(2.0)


def pulse(bits, t):
    """Continuous phase; each nominal symbol contains 2*k full cycles."""
    symbol_time = t * 3.0 / 4.0
    index = np.floor(symbol_time).astype(int)
    # Define the waveform with the upstream C encoder. No local matrix calls.
    tones = np.zeros(85, int)
    if isinstance(bits, str):
        tones[fec.DATA] = fec.reference(bits) + 1
    else:
        # Structured negative control. Real pilot positions, 63 independent
        # uniform tones instead of an encoded payload.
        if np.shape(bits) != (63,) or np.any((bits < 0) | (bits > 63)):
            raise ValueError("bad uncoded control")
        tones[fec.DATA] = bits + 1
    v = tones[np.clip(index, 0, 84)]
    return ((index >= 0) & (index < 85)) * np.exp(2j * np.pi * (2 * v * (symbol_time - index)))


def scatter(t, rng, sigma):
    # Complex Gaussian process, shaped as a finite Gaussian line, plus a
    # weak wider skirt. Pad in time so there is no seam within the burst.
    f = fft.fftfreq(2 * len(t), 1.0 / RATE)
    density = (
        np.exp(-0.5 * (f / sigma) ** 2) / sigma + 0.1 * np.exp(-0.5 * (f / 0.85) ** 2) / 0.85
    )
    a = complex_normal(rng, len(f)) * np.sqrt(density / density.mean())
    return fft.ifft(a, norm="ortho")[: len(t)]


def add_signal(noise, bits, snr_db, rng, lag=0.0, hz=0.0, drift=0.0, sigma=0.22, flat=False):
    """Nominal 2500 Hz SNR sums per-feed ratios in expectation over fading."""
    mask = np.all(noise.iq != 0, axis=0)
    # Estimate each feed's noise density with 256 samples per FFT
    # so one white-noise bin has variance equal to that of a complex sample.
    frames = noise.iq.reshape(len(noise.iq), -1, NS)
    live = mask.reshape(-1, NS).all(axis=1)
    f = fft.fft(frames[:, live], axis=2, norm="ortho")[:, :, np.arange(-80, 81)]
    gain = np.sqrt(np.median(abs(f) ** 2, axis=(1, 2)) / np.log(2.0))
    pol = complex_normal(rng, len(gain))
    pol /= np.linalg.norm(pol)
    t = np.arange(N) / RATE - LEAD - lag
    envelope = 1.0 if flat else scatter(t, rng, sigma)
    phi = (hz - MIDDLE) * t + 0.5 * drift * (t - 56.0) ** 2
    sig = pulse(bits, t) * envelope * np.exp(2j * np.pi * phi)
    amplitude = np.sqrt(10.0 ** (snr_db / 10.0) * 2500.0 / RATE)
    y = noise.iq + (gain * pol * amplitude)[:, None] * sig[None, :] * mask
    return Block(y.astype(np.complex64))


def scene(noises, bits, snr, rng, stress=False):
    # Independent receiver residuals plus one unknown epoch-wide error.
    dt = rng.uniform(-0.21, 0.21)
    df = rng.uniform(-0.6, 0.6)
    slope = rng.uniform(-0.002, 0.002)
    sigma = rng.uniform(0.08, 0.40)
    return [
        add_signal(
            x,
            bits,
            snr + rng.uniform(-1.0, 1.0),
            rng,
            dt + rng.uniform(-0.28, 0.28) * (1 if stress else 0.4),
            df + rng.uniform(-1.35, 1.35) * (1 if stress else 0.32),
            slope + rng.uniform(-0.005, 0.005) * (1 if stress else 0.5),
            sigma=sigma,
        )
        for x in noises
    ]
