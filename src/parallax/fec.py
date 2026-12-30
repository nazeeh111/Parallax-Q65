"""No-AP QRA decoding, plus an independent matrix implementation of Q65."""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np

S = 4 / 3  # seconds per symbol
SEP = 2 / S  # Q65 B, Hz
SYNC = (
    np.array(
        [1, 9, 12, 13, 15, 22, 23, 26, 27, 33, 35, 38, 46, 50, 55, 60, 62, 66, 69, 74, 76, 85]
    )
    - 1
)
DATA = np.setdiff1d(np.arange(85), SYNC)
GEN = np.loadtxt(Path(__file__).with_name("generator.txt"), dtype=np.uint8)
ROOT = Path(__file__).resolve().parents[2]
_LOCK = Lock()


def gf64():
    """Schoolbook carryless multiply, modulo x^6 + x + 1."""
    a, b = np.indices((64, 64), dtype=np.uint8)
    product = np.zeros_like(a)
    for _ in range(6):
        product ^= (b & 1) * a
        a = (a << 1) ^ ((a >> 5) * 67)
        b >>= 1
    return product


MUL = gf64()


def crc(x):
    """Polynomial remainder, independent of the upstream reflected LFSR."""
    if len(x) != 13 or any(not 0 <= v < 64 for v in x):
        raise ValueError("expected thirteen six-bit symbols")
    bits = "".join(f"{i:06b}"[::-1] for i in x)
    n = int(bits, 2) << 12
    while n.bit_length() > 12:
        n ^= 0x180F << (n.bit_length() - 13)
    n = int(f"{n:012b}"[::-1], 2)
    return n & 63, n >> 6


def unpack(bits):
    if len(bits) != 77 or set(bits) - {"0", "1"}:
        raise ValueError("expected 77 bits")
    return np.array([int((bits + "0")[j : j + 6], 2) for j in range(0, 78, 6)], np.int32)


def encode(bits):
    x = unpack(bits)
    v = np.r_[x, crc(x)]
    return np.concatenate((x, np.bitwise_xor.reduce(MUL[GEN, v], axis=1)))


def tones(bits):
    out = np.zeros(85, dtype=np.int32)
    out[DATA] = encode(bits) + 1
    return out


@lru_cache(maxsize=1)
def _lib():
    lib = ct.CDLL(str(ROOT / "build/libq65.so"))
    ints = np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS")
    floats = np.ctypeslib.ndpointer(np.float32, flags="C_CONTIGUOUS")
    lib.reference_encode.argtypes = [ints, ints]
    lib.decode.argtypes = [floats, ct.c_int, ints, ints, ct.c_void_p]
    u8 = np.ctypeslib.ndpointer(np.uint8, flags="C_CONTIGUOUS")
    lib.candidates.argtypes = [floats, u8, u8, ct.c_int, ct.c_int, u8, ct.c_int, ints]
    return lib


def reference(bits):
    out = np.empty(63, np.int32)
    with _LOCK:
        if _lib().reference_encode(unpack(bits), out) < 0:
            raise RuntimeError("WSJT-X encoder failed")
    return out


@dataclass(frozen=True)
class Word:
    bits: str
    crc_symbols: tuple[int, int]
    iterations: int


def verify(x, y, iterations):
    if len(x) != 15 or len(y) != 63 or np.any((x < 0) | (x > 63)) or x[12] & 1:
        return None
    checksum = tuple(map(int, x[13:]))
    if checksum != crc(x[:13]):
        return None
    bits = "".join(f"{v:06b}" for v in x[:13])[:-1]
    if not np.array_equal(encode(bits), y):
        raise RuntimeError("encoder disagreement")
    return Word(bits, checksum, iterations)


def decode(logp, iterations=30, extrinsic=False):
    """Only the 63 x 64 channel evidence array enters the decoder."""
    logp = np.asarray(logp, dtype=np.float32)
    if logp.shape != (63, 64) or not np.isfinite(logp).all() or not 1 <= iterations <= 200:
        raise ValueError("bad channel likelihoods or iteration cap")
    p = np.exp(np.maximum(logp - logp.max(axis=1, keepdims=True), -45))
    p = np.ascontiguousarray(p / p.sum(axis=1, keepdims=True))
    u, y = np.empty(15, np.int32), np.empty(63, np.int32)
    ext = np.empty_like(p) if extrinsic else None
    with _LOCK:
        rc = _lib().decode(p, iterations, u, y, None if ext is None else ext.ctypes.data)
    if rc == -99:
        raise RuntimeError("WSJT-X initialization failed")
    if extrinsic:
        return decode(logp, iterations), ext
    return verify(u, y, rc + 1) if rc >= 0 else None


def external(logp, iterations=10):
    """Raw sum-product extrinsics, excluding the corresponding observed row."""
    x = np.asarray(logp, dtype="f4")
    if x.shape != (63, 64) or not np.isfinite(x).all() or not 1 <= iterations <= 200:
        raise ValueError("bad external sweep")
    p = np.exp(np.maximum(x - x.max(axis=1, keepdims=True), -45))
    p = np.ascontiguousarray(p / p.sum(axis=1, keepdims=True))
    ext = np.empty_like(p)
    with _LOCK:
        rc = _lib().decode(
            p, iterations, np.empty(15, np.int32), np.empty(63, np.int32), ext.ctypes.data
        )
    if rc != -98 or not np.isfinite(ext).all():
        raise RuntimeError("extrinsic pass failed")
    return np.maximum(ext, 0.0)


ROWS = np.ascontiguousarray(np.vstack([np.eye(15, dtype=np.uint8)[:13], GEN]))


def ordered(logp, order=3, radix=4, capacity=48):
    """Infer a 15-symbol word from reliable *received* rows, then check CRC.

    The returned entries are only proposals. A CRC pass can easily happen
    by chance in a list. A calibrated recognition test must follow.
    """
    x = np.ascontiguousarray(logp, dtype="f4")
    if x.shape != (63, 64) or not 1 <= capacity <= 500 or not np.isfinite(x).all():
        raise ValueError("invalid ordered-statistics input")
    out = np.empty((capacity, 15), dtype="u1")
    attempts = np.zeros(1, dtype=np.int32)
    n = _lib().candidates(x, ROWS, MUL, order, radix, out, capacity, attempts)
    if n < 0:
        raise ValueError("invalid search settings")
    hits = []
    for u in out[:n]:
        bits = "".join(f"{v:06b}" for v in u[:13])[:-1]
        hit = verify(u, reference(bits), 0)
        if hit is None:
            raise RuntimeError("failed independent verification")
        hits.append(hit)
    return int(attempts[0]), hits
