"""Canonical single-datagram evidence exchange. No addresses or side channel."""

from __future__ import annotations

import struct
import zlib

import numpy as np

from .station import BIN, Report, State

HEADER = 128
PRE = struct.Struct("<4sBBBB16sBB")
DESC = struct.Struct("<bbbBfffff")
SYMBOLS = 63 * 64
DEPTHS = (1, 2, 4, 8)


def size(bits, count=2):
    if bits not in DEPTHS or count not in (1, 2, 4) or count * bits > 16:
        raise ValueError("unsupported format")
    return HEADER + count * SYMBOLS * bits // 8


def _encode(x, bits, scale):
    # Square-root companding. Keep precision around the noise floor.
    y = (x - x.min(axis=1, keepdims=True)) / scale
    if bits == 1:
        q = (y > 0.24).astype(np.uint8)
    else:
        q = np.rint(np.sqrt(np.clip(y, 0.0, 1.0)) * ((1 << bits) - 1)).astype(np.uint8)
    return np.bitwise_or.reduce(
        q.reshape(-1, 8 // bits) << np.arange(0, 8, bits, dtype="u1"), axis=1
    ).tobytes()


def _decode(raw, bits, scale):
    k = np.frombuffer(raw, "u1")[:, None] >> np.arange(0, 8, bits, dtype="u1")
    levels = (1 << bits) - 1
    q = ((k & levels).astype("f4") / levels).reshape(63, 64)
    x = q * q * scale if bits > 1 else q * (0.285 * scale)
    return x - x.max(axis=1, keepdims=True)


def _check_fields(nlive, npilot, desc):
    if not (0 <= nlive <= 63 and 4 <= npilot <= 22):
        raise ValueError("coverage out of range")
    for dt, f, drift, width, pilot, rho, w, mix in desc:
        if not (
            abs(dt) <= 5 / 6
            and abs(f) <= 2.26
            and drift in (0.0, 2 * BIN / 56, -2 * BIN / 56)
            and width in (0, 1)
            and -10 <= pilot <= 4096
            and 0.1 <= rho <= 10.1
            and -50 <= w <= 4096
            and 0 <= mix <= 1
        ):
            raise ValueError("invalid hypothesis fields")


def pack(report, bits=8, count=2):
    """One, two or four maps plus a 128-byte versioned header."""
    msg = bytearray(size(bits, count))
    if len(report.tag) != 16 or len(report.states) < count:
        raise ValueError("invalid report")
    PRE.pack_into(msg, 0, b"PLX2", 2, bits, count, 0, report.tag, report.nlive, report.npilot)
    for j, s in enumerate(report.states[:count]):
        desc = (s.lag, s.hz, s.rate, s.width, s.pilot, s.rho, s.weight, s.corr)
        _check_fields(report.nlive, report.npilot, [desc])
        if s.ll.shape != (63, 64) or not np.isfinite(s.ll).all():
            raise ValueError("bad likelihoods")

        x = s.ll - s.ll.min(axis=1, keepdims=True)
        scale = max(
            0.01,
            float(np.max(x))
            if bits == 8
            else min(
                float(np.max(x)),
                float(np.sqrt(np.mean(np.square(x)))) * (4.5 if bits <= 2 else 10.0),
            ),
        )
        scale = np.float32(scale)
        if not 0.0 < scale <= 128:
            raise ValueError("invalid quantizer range")
        grid = (round(6 * s.lag), round(s.hz / BIN), round(s.rate * 56 / BIN))
        if not np.allclose(
            [grid[0] / 6, grid[1] * BIN, grid[2] * BIN / 56], desc[:3], atol=1.0e-6
        ):
            raise ValueError("off-grid state")
        DESC.pack_into(
            msg,
            28 + j * DESC.size,
            *grid,
            int(s.width),
            s.pilot,
            s.rho,
            s.weight,
            s.corr,
            scale,
        )
        b = _encode(s.ll, bits, scale)
        msg[HEADER + j * len(b) : HEADER + (j + 1) * len(b)] = b
    struct.pack_into("<I", msg, 124, zlib.crc32(msg))
    return bytes(msg)


def unpack(data):
    if len(data) < HEADER:
        raise ValueError("truncated packet")
    magic, version, bits, n, zero, tag, nlive, npilot = PRE.unpack_from(data)
    if magic != b"PLX2" or version != 2 or zero or len(data) != size(bits, n):
        raise ValueError("invalid packet")
    if any(data[PRE.size : 28] + data[28 + n * DESC.size : 124]):
        raise ValueError("nonzero reserved field")
    (given,) = struct.unpack_from("<I", data, 124)
    if given != zlib.crc32(data[:124] + bytes(4) + data[128:]):
        raise ValueError("packet checksum mismatch")
    desc = [DESC.unpack_from(data, 28 + j * DESC.size) for j in range(n)]
    states = []
    stride = SYMBOLS * bits // 8
    for j, params in enumerate(desc):
        t, f, d, width, pilot, rho, w, mix, scale = params
        params = (t / 6, f * BIN, d * BIN / 56, width, pilot, rho, w, mix)
        _check_fields(nlive, npilot, [params])
        if not 0.0 < scale <= 128:
            raise ValueError("invalid quantizer range")
        ll = _decode(data[HEADER + j * stride : HEADER + (j + 1) * stride], bits, scale)
        states.append(State(*params, ll))
    return Report(tag, nlive, npilot, tuple(states))
