"""Independent high-rate injection check in reserved Dwingeloo receiver noise.

Run from the root with PYTHONPATH=src. Uses an away-from-echo band only.
Creates no IQ copy on disk. This smoke test is outside the sensitivity study.
"""

from __future__ import annotations

import json

import numpy as np

from parallax import fec
from parallax.catalog import FS, IQ, ROOT, data_path, digest, paths
from parallax.front import channelize, predict
from parallax.fusion import receive
from parallax.samples import Block
from parallax.station import analyze, expanded
from parallax.wire import pack


def run(root=IQ):
    m = paths("1158", "dwingeloo")[0]
    raw = root / data_path(m)
    expected = json.loads((ROOT / "protocol/streams.json").read_text())[data_path(m)]
    if digest(raw) != expected:
        raise ValueError("wrong RF input")
    src = np.memmap(raw, mode="r", dtype="<i2").reshape(-1, 2)
    st, c = predict("1158", "dwingeloo")
    # Extract an integer-second slice generously bracketing the delayed frame.
    start = int(st) - 5
    x = np.array(src[start * FS : (start + 126) * FS], copy=True)
    lag = st - start
    carrier = -7100
    v = channelize(x, lag, c, [carrier])[0]
    density = np.median(
        abs(np.fft.fft(v.reshape(-1, 256), norm="ortho", axis=1)[:, np.arange(-80, 81)]) ** 2
    ) / np.log(2.0)
    # Match the nominal signal reference using the noise in this channel.
    level = -24.0
    amp = np.sqrt(density * 2500 / FS * 10 ** (level / 10.0))
    rng = np.random.default_rng(23981)
    bits = "".join(map(str, rng.integers(0, 2, size=77)))
    tone = np.zeros(85, int)
    tone[fec.DATA] = 1 + fec.reference(bits)
    phase_model = np.polynomial.Polynomial(c).integ()
    before = x.copy()
    for second in range(126):
        t = np.arange(FS, dtype=float) / FS + second - lag
        sym = np.floor(0.75 * t).astype(int)
        valid = (sym >= 0) & (sym < 85)
        t = t[valid]
        if not len(t):
            continue
        # Integrate the radio-frequency sweep at the full 250 kS/s.
        phase = phase_model(t) + t * (carrier + 0.375 + 1.5 * tone[sym[valid]])
        signal = amp * np.exp(2j * np.pi * phase)
        y = x[second * FS : (second + 1) * FS]
        target = y[valid] + np.stack((signal.real, signal.imag), axis=1)
        y[valid] = np.rint(target).clip(-32768, 32767).astype("<i2")
    out = channelize(x, lag, c, [carrier])[0]
    packet = pack(expanded(analyze(Block(out[None, :]))), 4, 4)
    result = receive([packet])
    if not result.word or result.word.bits != bits:
        raise RuntimeError("full-rate RF injection failed")
    actual = 10 * np.log10(
        np.mean(abs((out - v)[4 * 192 : 115 * 192]) ** 2) / density * 192 / 2500
    )
    if abs(actual - level) > 0.25:
        raise ValueError("wrong power calibration")
    return dict(
        check="dev_full_rate",
        input_sha256=expected,
        rate=FS,
        offset_hz=carrier,
        snr_requested_db=level,
        snr_measured_db=round(float(actual), 4),
        changed_scalars=int(np.count_nonzero(x != before)),
        exact_bits=77,
        packet_bytes=len(packet),
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
