"""An 8192-byte time-domain report, including every scale, gap and pilot hint."""

from __future__ import annotations

import hashlib
import struct
import zlib
from dataclasses import dataclass

import numpy as np
from scipy.signal import resample

from parallax.samples import SECONDS, Block, N

from .radio import Bank, Peak, beam

LENGTH = 8192
HEADER = 272
RATE = 132
SAMPLES = RATE * SECONDS
BASE = struct.Struct("<4sBBBB16s8s")
MODE = struct.Struct("<bbbxf")
CRC = 268
TICKS = 960


def event_tag(event):
    return hashlib.sha256(event.encode("utf-8")).digest()[:8]


def _quartets(q):
    return (q[::2] | (q[1::2] << 4)).tobytes()


def _encode(z, mask):
    x = resample(z, SAMPLES, axis=-1)
    if len(x) == 1:
        a = x[0].view("f4").reshape(-1, 2)
        live = mask[(np.arange(SAMPLES) * TICKS) // SAMPLES]
        std = np.sqrt(np.mean(a[live] ** 2))
        if std < 1.0e-6:
            raise ValueError("empty projected channel")
        # Four scalar cells per quadrature with an approximately Gaussian input.
        q = (a > 0).astype("u1") * 2 + (np.abs(a) > 0.982 * std).astype("u1")
        return _quartets(q[:, 0] | (q[:, 1] << 2))
    # Keep both polarizations at one sign bit per component if local
    # evidence is too weak to trust a receive beam.
    codes = (x.real > 0).astype("u1") | ((x.imag > 0).astype("u1") << 1)
    return _quartets(codes[0] | (codes[1] << 2))


def _recover(body, n):
    raw = np.frombuffer(body, dtype="u1")
    q = np.stack([raw & 15, raw >> 4], axis=1).reshape(-1)
    if n == 1:
        levels = np.array([-0.453, -1.51, 0.453, 1.51], dtype="f4")
        x = (levels[q & 3] + 1j * levels[q >> 2])[None, :]
    else:
        s = np.array([-1, 1], dtype="f4")
        x = np.stack([s[(q >> j) & 1] + 1j * s[(q >> (j + 1)) & 1] for j in (0, 2)])
    return resample(x, N, axis=-1).astype("c8")


def send(block, event="", source=None):
    if source is None:
        source = block.tag
    if len(source) != 16:
        raise ValueError("bad feed identity")
    bank = Bank(block)
    z = bank.z
    if len(z) == 2 and bank.peaks[0].score >= 9:
        projected, ratio, compatibility = beam(z, bank.live, bank.peaks[0])
        if ratio > 1.65 and compatibility >= -4.5:
            z = projected
    mask = bank.live.reshape(TICKS, -1).all(axis=1)
    if mask.sum() < 180:
        raise ValueError("less than 22.5 s of usable exposure")
    packet = bytearray(LENGTH)
    BASE.pack_into(packet, 0, b"PHQ1", 1, len(z), len(block.iq), 6, source, event_tag(event))
    packet[32:152] = np.packbits(mask, bitorder="little").tobytes()
    for i, p in enumerate(bank.peaks):
        MODE.pack_into(packet, 152 + i * MODE.size, p.tick, p.rate, p.bin, p.score)
    body = _encode(z, mask)
    if len(body) != LENGTH - HEADER:
        raise RuntimeError("incorrect wire length")
    packet[HEADER:] = body
    struct.pack_into("<I", packet, CRC, zlib.crc32(packet))
    return bytes(packet)


@dataclass
class Packet:
    tag: bytes
    event: bytes
    original_feeds: int
    transmitted_feeds: int
    hints: tuple[Peak, ...]
    bank: Bank


def read(data):
    if len(data) != LENGTH:
        raise ValueError("expected exactly 8192 bytes")
    if struct.unpack_from("<I", data, CRC)[0] != zlib.crc32(
        data[:CRC] + bytes(4) + data[HEADER:]
    ):
        raise ValueError("bad transport checksum")
    magic, version, n, source, h, tag, event = BASE.unpack_from(data)
    if (
        magic != b"PHQ1"
        or version != 1
        or n not in (1, 2)
        or source not in (1, 2)
        or n > source
        or h != 6
        or any(data[200:CRC])
        or tag[:8] == bytes(8)
        or (source == 1) != (tag[8:] == bytes(8))
    ):
        raise ValueError("bad packet format")
    mask = np.unpackbits(np.frombuffer(data[32:152], "u1"), bitorder="little").astype(bool)
    if mask.sum() < 180:
        raise ValueError("too little exposure")
    hints = []
    for i in range(6):
        j = 152 + i * MODE.size
        dt, rate, f, p = MODE.unpack_from(data, j)
        if data[j + 3] or abs(dt) > 12 or abs(rate) > 2 or abs(f) > 48 or not -25 <= p <= 4096:
            raise ValueError("bad pilot hint")
        hints.append(Peak(dt, rate, f, p))
    iq = _recover(data[HEADER:], n)
    iq[:, ~np.repeat(mask, N // TICKS)] = 0
    return Packet(tag, event, source, n, tuple(hints), Bank(Block(iq)))
