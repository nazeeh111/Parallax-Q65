"""Strict, read-only single-event SigMF adapter. Read no free-text identifiers."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import fft

from parallax.samples import LEAD, MIDDLE, RATE, SECONDS, Block, N


@dataclass(frozen=True)
class Pass:
    """Coarse, independently known receiver settings. Hz relative to zero IF."""

    start: float = 3.0
    tone: float = -48.0
    drift: float = 0.0
    curvature: float = 0.0
    inverted: bool = False

    def validate(self, fs, length):
        if not all(
            math.isfinite(x) for x in (self.start, self.tone, self.drift, self.curvature)
        ):
            raise ValueError("non-finite tracking model")
        if self.start < -3 or self.start > length / fs + 2:
            raise ValueError("nominal start falls outside the recording")
        if abs(self.drift) > 15 or abs(self.curvature) > 0.03:
            raise ValueError("coarse track is outside the supported drift range")
        t = np.linspace(-4, 118, 125)
        freq = self.tone + MIDDLE + t * (self.drift + 0.5 * self.curvature * t)
        if np.max(abs(freq)) + 70 >= fs / 2:
            raise ValueError("expected Q65 band extends past a sample-rate edge")


def _type(name):
    if name in ("ci8", "cu8"):
        return np.dtype("i1" if name == "ci8" else "u1")
    m = re.fullmatch(r"c(i16|i32|f32|f64)_(le|be)", name)
    if not m:
        raise ValueError("use complex ci8, cu8, ci16, ci32, cf32 or cf64 IQ")
    x, end = m.groups()
    return np.dtype(("<" if end == "le" else ">") + x[0] + str(int(x[1:]) // 8))


def _meta(path):
    p = Path(path)
    if p.suffix == ".sigmf-data":
        p = p.with_suffix(".sigmf-meta")
    if p.suffix != ".sigmf-meta":
        raise ValueError("input must be a SigMF metadata or data path")
    if re.search(
        r"effelsberg|mpifr|(?:^|[_./-])(?:tx|transmit(?:ted)?)(?:[_./-]|$)",
        str(p.resolve()),
        re.I,
    ):
        raise ValueError("only eligible receiver files are supported")
    if p.is_symlink() or not p.is_file():
        raise ValueError("a local SigMF metadata file is required")
    if p.stat().st_size > 4_000_000:
        raise ValueError("metadata is too large")
    data = p.with_suffix(".sigmf-data")
    if data.is_symlink() or not data.is_file():
        raise ValueError("a matching local data file is required")
    root = json.loads(p.read_bytes())
    if not isinstance(root, dict) or not isinstance(root.get("global"), dict):
        raise ValueError("invalid SigMF metadata root")
    if not isinstance(root.get("captures"), list) or not all(
        isinstance(c, dict) for c in root["captures"]
    ):
        raise ValueError("invalid capture list")
    if not isinstance(root.get("annotations", []), list) or not all(
        isinstance(c, dict) for c in root.get("annotations", [])
    ):
        raise ValueError("invalid annotation list")
    g = root["global"]
    name = g["core:datatype"]
    dtype = _type(name)
    rate = g["core:sample_rate"]
    if not isinstance(rate, (int, float)) or not 160 <= rate <= 2000000 or int(rate) != rate:
        raise ValueError("use a whole-number rate from 160 to 2000000 samples per second")
    fs = int(rate)
    if (
        g.get("core:offset", 0)
        or g.get("core:trailing_bytes", 0)
        or g.get("core:dataset", data.name) != data.name
    ):
        raise ValueError(
            "provide a standard contiguous SigMF pair without extra bytes or external paths"
        )
    captures = root["captures"]
    if (
        len(captures) != 1
        or captures[0]["core:sample_start"] != 0
        or captures[0].get("core:header_bytes", 0)
    ):
        raise ValueError(
            "one contiguous, constant-frequency capture starting at sample 0 is required"
        )
    channels = g.get("core:num_channels", 1)
    if type(channels) is not int or channels not in (1, 2):
        raise ValueError("use one or two complex channels")
    size = data.stat().st_size
    if size % (2 * dtype.itemsize * channels) or size == 0:
        raise ValueError("missing or partial complex sample")
    raw = np.memmap(data, mode="r", dtype=dtype).reshape(-1, channels, 2)
    gaps = []
    for row in root.get("annotations", []):
        if str(row.get("core:label", "")).strip().lower() in ("no data", "gap", "missing"):
            i, n = row["core:sample_start"], row["core:sample_count"]
            if type(i) is not int or type(n) is not int or min(i, n) < 0 or i + n > len(raw):
                raise ValueError("invalid gap annotation")
            gaps.append((i / fs, (i + n) / fs))
    # Compare paired feeds' acquisition times, without forwarding them.
    return raw, fs, gaps, captures[0].get("core:datetime"), captures[0].get("core:frequency")


def _project(raw, fs, gaps, tracking):
    """One-second overlap-save subband mixer. Bounded memory for high-rate IQ."""
    tracking.validate(fs, len(raw))
    guard = fs // 4
    size = fs + 2 * guard
    # Project only the occupied frequency band. The input period is padded
    # to 1.5 s at even rates. For odd rates use exact CZT evaluation.
    out = np.zeros((raw.shape[1], N), dtype="c8")
    first = round((tracking.start - LEAD) * fs)
    live_t = np.arange(N) / RATE + first / fs
    valid = (live_t >= 0) & (live_t < len(raw) / fs)
    for a, b in gaps:
        valid &= (live_t < a - 0.125) | (live_t >= b + 0.125)
    track = np.polynomial.Polynomial(
        [tracking.tone + MIDDLE, tracking.drift, 0.5 * tracking.curvature]
    )
    phase = track.integ()
    nfft = 3 * RATE // 2
    bins = np.arange(-nfft // 2, nfft // 2)
    fixed = size * RATE == fs * nfft
    if not fixed:
        from scipy.signal import CZT

        synthesis = CZT(
            len(bins),
            m=RATE,
            w=np.exp(2j * np.pi * fs / (size * RATE)),
            a=np.exp(-2j * np.pi * guard / size),
        )
    hz = bins * fs / size
    shape = np.cos(np.clip((abs(hz) - 60) / 17, 0, 1) * np.pi / 2) ** 2
    shape /= np.sqrt(size * size * RATE / fs)
    u = guard / fs + np.arange(RATE) / RATE
    subcarrier = np.exp(2j * np.pi * hz[0] * u)
    for s in range(SECONDS):
        ix = slice(s * RATE, (s + 1) * RATE)
        if not valid[ix].any():
            continue
        origin = first + s * fs - guard
        t0 = origin / fs - tracking.start
        i, j = max(0, origin), min(len(raw), origin + size)
        if i >= j:
            continue
        x = np.zeros((raw.shape[1], size), dtype="c8")
        src = raw[i:j].astype("f4")
        if raw.dtype.kind == "u":
            src -= 127.5
        if not np.isfinite(src).all():
            raise ValueError("non-finite recording")
        x[:, i - origin : j - origin] = src.view("c8").reshape(-1, raw.shape[1]).T
        if tracking.inverted:
            x = x.conj()
        k = int(round(track(t0 + 0.75) * size / fs))
        # Avoid phase discontinuities, including at one-second boundaries.
        ft = fft.fft(x, axis=-1, overwrite_x=True)[:, (k + bins) % size] * shape
        if fixed:
            y = fft.ifft(fft.ifftshift(ft, axes=1), axis=1, norm="forward")[
                :, RATE // 4 : RATE // 4 + RATE
            ]
        else:
            y = synthesis(ft) * subcarrier
        cycle = (k * fs / size) * u - phase(t0 + u)
        out[:, ix] = y * np.exp(2j * np.pi * cycle)
    out[:, ~valid] = 0
    return out


def read_station(files, tracking=Pass()):
    """Accept one interleaved capture or two synchronized single-feed files."""
    if not 1 <= len(files) <= 2:
        raise ValueError("provide one or two files per station")
    streams = [_meta(p) for p in files]
    if sum(a.shape[1] for a, *_ in streams) > 2:
        raise ValueError("too many feeds in one station")
    a, fs, _, stamp, center = streams[0]
    for b, r, _, ts, f in streams[1:]:
        if r != fs or len(a) != len(b) or stamp != ts or f != center:
            raise ValueError("paired feeds disagree on rate, length, timestamp or tuning")
    samples = np.concatenate(
        [_project(raw, rate, gaps, tracking) for raw, rate, gaps, _, _ in streams]
    )
    return Block(samples)


def discover(directory):
    """One capture per station or adjacent .chan0 / .chan1 feed files."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError("give a directory containing one epoch of receiver SigMF pairs")
    pairs = {}
    for meta in sorted(directory.glob("*.sigmf-meta")):
        tag = re.sub(r"\.chan[01]$", "", meta.stem)
        pairs.setdefault(tag, []).append(meta)
    if not 2 <= len(pairs) <= 16:
        raise ValueError("one epoch needs 2 to 16 distinct stations")
    if any(
        len(files) > 2
        or (len(files) == 2 and {p.stem[len(tag) :] for p in files} != {".chan0", ".chan1"})
        for tag, files in pairs.items()
    ):
        raise ValueError("ambiguous channel grouping")
    return list(pairs.values())


def observation_tag(files):
    """Fingerprints precede all shifts and filtering. A retune cannot add a vote."""
    import hashlib

    fingerprints = []
    for path in files:
        raw, _, _, _, _ = _meta(path)
        for i in range(raw.shape[1]):
            h = hashlib.sha256()
            for start in range(0, len(raw), 1 << 18):
                h.update(np.ascontiguousarray(raw[start : start + (1 << 18), i]).view("u1"))
            fingerprints.append(h.digest()[:8])
    if len(set(fingerprints)) != len(fingerprints):
        raise ValueError("same feed supplied twice")
    return b"".join(sorted(fingerprints)).ljust(16, b"\0")


def arrival_time(files, tracking):
    _, _, _, stamp, _ = _meta(files[0])
    if stamp is None:
        return None
    return parse_utc(stamp) + tracking.start


def parse_utc(value):
    from datetime import datetime, timezone

    if not isinstance(value, str):
        raise ValueError("a UTC timestamp is required")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("use an ISO 8601 timestamp such as 2000-01-01T00:00:00Z") from exc
    if not dt.tzinfo:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def resolve_track(files, tracking, arrival=None, carrier=None):
    """Resolve a sky clock and RF frequency locally if recordings differ."""
    from dataclasses import replace

    raw, rate, _, stamp, center = _meta(files[0])
    if arrival is not None:
        if stamp is None:
            raise ValueError("arrival in UTC needs core:datetime on every capture")
        tracking = replace(tracking, start=parse_utc(arrival) - parse_utc(stamp))
    if carrier is not None:
        if not isinstance(center, (int, float)) or not math.isfinite(center):
            raise ValueError("absolute sync frequency needs core:frequency on every capture")
        tracking = replace(tracking, tone=carrier - center)
    tracking.validate(rate, len(raw))
    return tracking
