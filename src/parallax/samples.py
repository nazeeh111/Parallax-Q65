"""Receiver input contract, independent of the acquisition catalogue."""

import hashlib
from dataclasses import dataclass

import numpy as np

RATE = 192
NS = 256
SECONDS = 120
N = RATE * SECONDS
LEAD = 3
MIDDLE = 48


@dataclass(frozen=True)
class Block:
    """Anonymous dual or single stream. Zeros encode missing samples."""

    iq: np.ndarray

    def __post_init__(self):
        if (
            self.iq.dtype != np.complex64
            or self.iq.shape not in ((1, N), (2, N))
            or not np.isfinite(self.iq).all()
        ):
            raise ValueError("expected one or two finite 120 s complex64 streams")
        if len(self.iq) > 1 and np.array_equal(self.iq[0], self.iq[1]):
            raise ValueError("duplicate feed")

    @property
    def tag(self):
        # 64-bit content fingerprints for accidental duplication control.
        # This also catches a single feed resent as part of a dual-feed packet.
        codes = sorted(
            hashlib.sha256(np.ascontiguousarray(x, dtype="<c8").view("u1")).digest()[:8]
            for x in self.iq
        )
        return b"".join(codes).ljust(16, b"\0")
