"""SigMF measurement adapter. The decoder receives only anonymous baseband samples."""

from __future__ import annotations

import numpy as np
from scipy import fft

from .catalog import FS, GEOMETRY, HEADERS, parse_time, paths
from .fec import DATA, SYNC
from .samples import LEAD, MIDDLE, NS, RATE, SECONDS, N

DIAL = 1000
PREAMBLE = 1.0
PAD = 1 / 8


def predict(epoch, site):
    header = HEADERS[paths(epoch, site)[0]]
    ep = GEOMETRY["epochs"][epoch]
    track = ep["tracks"][site]
    start = parse_time(ep["utc"]) - parse_time(header["time"]) + track["delay_s"]
    # The CAMRAS Q65 file has a second of leading silence. Account for
    # the receiver-time difference over that second and the additional
    # Doppler on the 1 kHz audio carrier.
    poly = np.polynomial.Polynomial(track["doppler_hz"])
    dt = PREAMBLE * (1 - poly(0.0) / GEOMETRY["rf_hz"])
    shifted = poly(np.polynomial.Polynomial([dt, 1.0])) * (1 + DIAL / GEOMETRY["rf_hz"])
    return start + dt, shifted.coef


def valid_times(epoch, site):
    """Use the shared feed mask. Exclude a guard at the receiver zero-fill transitions."""
    st, _ = predict(epoch, site)
    t = np.arange(N) / RATE - LEAD + st
    good = np.ones(N, dtype=bool)
    for m in paths(epoch, site):
        for start, count in HEADERS[m]["gaps"]:
            good &= (t < start / FS - PAD) | (t >= (start + count) / FS + PAD)
    return good


def coverage(epoch, site):
    pos = LEAD * RATE + np.arange(85 * NS)
    live = valid_times(epoch, site)[pos].reshape(85, NS).mean(axis=-1)
    return {
        name: {
            "intact": int((live[ix] == 1).sum()),
            "erased": int((live[ix] == 0).sum()),
            "equivalent": float(live[ix].sum()),
        }
        for name, ix in [("pilot", SYNC), ("data", DATA)]
    }


def rotate(t, coefs):
    """Mix out the integral of the Doppler polynomial, t measured from echo onset."""
    c0, c1, c2, c3 = coefs
    phase = t * (c0 + t * (c1 / 2 + t * (c2 / 3 + t * c3 / 4)))
    return np.exp((-2j * np.pi) * phase).astype(np.complex64)


def window(sample0, available, size, read):
    a = max(0, sample0)
    b = min(sample0 + size, available)
    x = np.zeros(size, dtype="c8")
    if a < b:
        x[a - sample0 : b - sample0] = read(a, b)
    return x


def channelize(raw, onset, doppler, offsets, seconds=SECONDS):
    """One-second overlap-save FFT channelizer. Keep 192 Hz per requested carrier.

    Input is a memory-mapped pair of signed 16 bit values per complex sample.
    Mix each channel through a coarse 0.8 Hz grid and then exactly dechirp at
    the lower rate. The output has sync at -48 Hz for a zero-residual source.
    """
    offsets = np.asarray(offsets)
    if (
        offsets.ndim != 1
        or not len(offsets)
        or len(np.unique(offsets)) != len(offsets)
        or not np.isfinite(offsets).all()
    ):
        raise ValueError("carrier offsets must be distinct and finite")
    if not np.isfinite(onset) or len(doppler) != 4 or not np.isfinite(doppler).all():
        raise ValueError("bad Doppler model")
    predicted = np.polynomial.polynomial.polyval(
        np.arange(-LEAD - 1, seconds + 2), doppler
    )
    if (
        max(
            abs(offsets.min() + MIDDLE + predicted.min()),
            abs(offsets.max() + MIDDLE + predicted.max()),
        )
        + RATE / 2
        >= FS / 2
    ):
        raise ValueError("band outside complex sample rate")
    a = int(round((onset - LEAD) * FS))
    n1 = int(FS * (1 + 2 * PAD))
    n2 = int(RATE * (1 + 2 * PAD))
    i2 = int(PAD * RATE)
    # The filter is flat out to +/-65 Hz, leaving room for acquisition.
    bins = np.rint(fft.fftfreq(n2) * n2).astype(int)
    taper = np.cos(np.clip((np.abs(bins) * FS / n1 - 65) / 29, 0, 1) * np.pi / 2) ** 2
    filt = np.asarray(taper / np.sqrt(n1 * n2), dtype="f4")
    out = np.empty((len(offsets), seconds * RATE), dtype=np.complex64)

    def read(i, j):
        return raw[i:j].astype("<f4").view("<c8").reshape(-1)

    for second in range(seconds):
        i0 = a + second * FS - int(FS * PAD)
        t0 = i0 / FS - onset
        x = window(i0, len(raw), n1, read)
        if not x.any():
            out[:, second * RATE : (second + 1) * RATE] = 0
            continue
        f = np.polynomial.polynomial.polyval(t0 + PAD + 0.5, doppler) + offsets + MIDDLE
        centers = np.rint(f * n1 / FS).astype(int)
        ix = (centers[:, None] + bins) % n1
        # ifft with norm='forward' is unscaled. The chosen normalization
        # preserves the variance of white input noise in the flat passband.
        y = fft.ifft(
            fft.fft(x, overwrite_x=True)[ix] * filt,
            norm="forward",
            axis=1,
            overwrite_x=True,
        )
        y = y[:, i2 : i2 + RATE]
        u = PAD + np.arange(RATE, dtype=float) / RATE
        t = t0 + u
        residual = (centers * FS / n1)[:, None] * u - (offsets + MIDDLE)[:, None] * t
        z = y * rotate(t, doppler) * np.exp(2j * np.pi * residual).astype("c8")
        out[:, second * RATE : (second + 1) * RATE] = z
    return out
