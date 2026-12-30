"""Test the full exchange with heterogeneous SigMF and measured development noise.

Each synthetic wideband receiver holds only four reserved off-channel
recordings. Frequencies and clock origins of this fixture are invented.
No score from this engineering exercise belongs in a study table.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.signal import resample

from blind.blanks import materialize
from blind.core import ROOT, checksum, load, require, unpack

RF = 1296001000
OFFSETS = (-960, -480, 480, 960)
FORMATS = (
    (3072, "ci16_le", "<i2"),
    (3199, "cf32_be", ">f4"),
    (3520, "ci8", "i1"),
    (4096, "cu8", "u1"),
    (4800, "ci16_be", ">i2"),
    (5000, "cf64_le", "<f8"),
    (5999, "cf32_le", "<f4"),
)


def fixture(folder, windows):
    folder.mkdir()
    for radio, (fs, label, dtype) in enumerate(FORMATS):
        start = radio % 3
        lo = 42 * (radio - 3)
        t = np.arange(fs * 120) / fs
        z = np.zeros(len(t), dtype=complex)
        for path, offset in zip(windows, OFFSETS, strict=True):
            noise = np.fromfile(path / f"radio-{radio:02d}.sigmf-data", dtype="<c8")
            require(len(noise) == 120 * 192, "wrong development channel size")
            z += resample(noise / noise.std(), len(t)) * np.exp(2j * np.pi * offset * t)
        # Coarse timing, Doppler slope and curvature relative to nominal onset.
        cycles = lo * t - 0.006 * (t - 3) ** 2 / 2 - 2.33e-05 * (t - 3) ** 3 / 6
        z *= np.exp(2j * np.pi * cycles)
        x = np.pad(z, (start * fs, 0)).view("f8")
        if np.dtype(dtype).kind in ("i", "u"):
            x = np.rint(x * (16 if dtype in ("i1", "u1") else 2048))
            if dtype == "u1":
                x += 128
            limits = np.iinfo(dtype)
            x = np.clip(x, limits.min, limits.max)
        filename = folder / f"wide-{radio:02d}.sigmf-data"
        x.astype(dtype).tofile(filename)
        annotations = []
        if radio == 3:
            annotations.append(
                {"core:sample_start": 44 * fs, "core:sample_count": 9 * fs, "core:label": "gap"}
            )
        meta = {
            "global": {
                "core:datatype": label,
                "core:sample_rate": fs,
                "core:version": "1.2.0",
            },
            "captures": [
                {
                    "core:datetime": f"2026-08-01T11:20:0{3 - start}Z",
                    "core:frequency": RF + 48 - lo,
                    "core:sample_start": 0,
                }
            ],
            "annotations": annotations,
        }
        filename.with_suffix(".sigmf-meta").write_text(json.dumps(meta))


def invoke(*args):
    child = subprocess.run(
        [str(ROOT / "challenge"), *map(str, args)],
        cwd=ROOT,
        check=True,
        env=dict(os.environ, PARALLAX_PYTHON=sys.executable),
        text=True,
        stdout=subprocess.PIPE,
    )
    print(child.stdout, flush=True)
    return child.stdout


def exercise(root, iq):
    wide = root / "wide"
    fixture(wide, materialize(iq, root))
    trial, reply, score = root / "trial", root / "return.json", root / "score.json"
    settings = (
        "bands",
        wide,
        "--offsets",
        ",".join(map(str, OFFSETS)),
        "--arrival",
        "2026-08-01T11:20:06Z",
        "--carrier-hz",
        RF,
        "--drift",
        "-6e-3",
        "--curvature",
        "-2.33e-05",
        "--pilotless",
    )
    invoke(*settings, "--check")
    require(not trial.exists(), "preview wrote a trial")
    invoke(*settings, "-o", trial)
    packets = trial / "packets"
    require(len(list(packets.glob("*.phq"))) == 28, "incomplete packet set")
    invoke("solve", packets, "-o", reply)
    log = invoke("audit", packets, reply)
    invoke("grade", trial, reply, "-o", score)
    report = unpack(load(score))
    require(
        report["shared_recording"]
        and report["cases"] == 4
        and report["submission_sha256"] == checksum(unpack(load(reply)))
        and "Verified submission " + report["submission_sha256"] in log,
        "wrong challenge scorecard",
    )
    print("Completed the seven-format engineering check. No performance threshold was imposed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iq", type=Path, default=ROOT / "work/iq")
    args = parser.parse_args()
    cache = ROOT / "work"
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="band-check-", dir=cache, ignore_cleanup_errors=True) as d:
        exercise(Path(d), args.iq)


if __name__ == "__main__":
    main()
