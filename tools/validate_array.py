"""Seven full-rate analog-to-packet paths on development noise, pilots absent.

This single deterministic integration test is separate from blind validation.
It never projects the Venus carrier. It generates one private, temporary
SigMF pair at a time. Never point this script at a transmit directory.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

BASE = Path(__file__).resolve().parents[1]


def command(*args):
    return subprocess.run(
        [str(BASE / "listen"), *map(str, args)],
        cwd=BASE,
        env={**os.environ, "PARALLAX_PYTHON": sys.executable},
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def create(directory, site, index, payload, rng):
    from field.sigmf import Pass, _project, read_station
    from parallax import fec
    from parallax.catalog import FS, IQ, data_path, digest, paths
    from parallax.front import predict
    from parallax.samples import RATE, N

    key = data_path(paths("1158", site)[0])
    original = IQ / key
    expected = json.loads((BASE / "protocol/streams.json").read_bytes())[key]
    if digest(original) != expected:
        raise ValueError("raw source changed")
    onset, c = predict("1158", site)
    first = int(onset) - (4 + index % 3)
    center = float(c[0] - 5300)
    track = Pass(float(onset - first), center, float(c[1]), float(2 * c[2]))
    raw = np.memmap(original, mode="r", dtype="<i2").reshape(-1, 1, 2)[
        first * FS : (first + 123) * FS
    ]
    if len(raw) != 123 * FS:
        raise ValueError("incomplete window")
    before = _project(raw, FS, [], track)
    y = np.fft.fft(before.reshape(-1, 256), axis=1, norm="ortho")
    noise = np.median(abs(y[:, np.arange(-80, 81)]) ** 2) / np.log(2)
    snr = -31.0
    amplitude = float(np.sqrt(noise * 2500 / FS * 10 ** (snr / 10)))
    # At very small ADC amplitudes round-to-nearest changes the coherent
    # fundamental. Check that effect on a uniform circle independently.
    circle = amplitude * np.exp(2j * np.pi * np.arange(65536) / 65536)
    rounded = np.rint(circle.real) + 1j * np.rint(circle.imag)
    ratio = float((np.vdot(circle, rounded) / np.vdot(circle, circle)).real)
    bias = float(20 * np.log10(ratio)) if ratio > 0 else None
    dither = np.random.default_rng(175000 + index)
    print(
        site, "ADC amplitude", round(amplitude, 4), "nearest-rounding bias dB", bias, flush=True
    )
    delay = -1.15 + float(rng.uniform(-0.055, 0.055))
    residual = 4.785 + float(rng.uniform(-0.092, 0.092))
    slope = 0.0062 + float(rng.uniform(-0.0006, 0.0006))
    phi = float(rng.uniform(0.0, 1.0))
    # This modulation is evaluated independently of the channelized injector.
    # Each tone has an integer number of cycles per symbol. Never write a
    # signal sample in the 22 pilot dwells. Apply the sweep at ADC rate.
    tones = np.zeros(85, int)
    tones[fec.DATA] = 1 + fec.reference(payload)
    poly = np.polynomial.Polynomial([track.tone, track.drift, track.curvature / 2]).integ()
    path = directory / "one.sigmf-data"
    changed = 0
    total = 0
    with path.open("xb") as f:
        for sec in range(123):
            x = raw[sec * FS : (sec + 1) * FS, 0, :].copy()
            t = np.arange(FS) / FS + sec - track.start
            u = t - delay
            symbol = np.floor(0.75 * u).astype(int)
            tone = tones[np.clip(symbol, 0, 84)]
            active = (symbol >= 0) & (symbol < 85) & (tone != 0)
            a, b = t[active], u[active]
            p = (
                poly(a)
                + (residual + 1.5 * tone[active]) * b
                + 0.5 * slope * (b - 85 * 2 / 3) ** 2
                + phi
            )
            # Independent slow phase ripple, with 0.085 Hz side bands.
            p += 0.06 * np.sin(2 * np.pi * (0.085 * b + phi))
            z = amplitude * np.exp(2j * np.pi * p)
            v = x[active].astype("f8") + np.column_stack([z.real, z.imag])
            # Stochastic integer rounding preserves the expected input.
            # All rounding noise stays in the signal path being tested.
            lower = np.floor(v)
            v = (lower + (dither.random(v.shape) < v - lower)).clip(-32768, 32767).astype("<i2")
            changed += int(np.count_nonzero(x[active] != v))
            x[active] = v
            total += len(v)
            x.tofile(f)
    meta = path.with_suffix(".sigmf-meta")
    meta.write_text(
        json.dumps(
            {
                "global": {
                    "core:datatype": "ci16_le",
                    "core:sample_rate": FS,
                    "core:version": "1.2.0",
                },
                "captures": [{"core:sample_start": 0}],
                "annotations": [],
            }
        )
    )
    clean = read_station([meta], track)
    relative = np.arange(N) / RATE - 3.0 - delay
    ia = np.floor(relative * 0.75).astype(int)
    valid = (ia >= 0) & (ia < 85) & (tones[np.clip(ia, 0, 84)] > 0)
    active = valid & ((relative * 0.75 - ia) > 0.04) & ((relative * 0.75 - ia) < 0.96)
    measured = float(
        10 * np.log10(np.mean(abs((clean.iq - before)[:, active]) ** 2) / noise * RATE / 2500)
    )
    if not np.isfinite(measured) or not abs(measured - snr) <= 0.25 or abs(total - 84 * FS) > 3:
        raise ValueError(f"RF fidelity failure at {site}, {measured} dB in {total} samples")
    out = directory / f"p-{index}.phq"
    command(
        "pack",
        meta,
        "--event",
        "full-rate-developer-test",
        "--start",
        track.start,
        "--tone-hz",
        track.tone,
        "--drift",
        track.drift,
        "--curvature",
        track.curvature,
        "-o",
        out,
    )
    if out.stat().st_size != 8192:
        raise ValueError("unexpected packet size")
    print(site, round(measured, 3), "dB", out.stat().st_size, "bytes", flush=True)
    path.unlink()
    meta.unlink()
    return (
        out,
        clean,
        {
            "source": expected,
            "adc_amplitude": round(amplitude, 5),
            "nearest_rounding_bias_db": round(bias, 5) if bias is not None else None,
            "active_samples": total,
            "changed_scalars": changed,
            "snr_measured_db": round(measured, 4),
            "start_error_s": delay,
            "carrier_error_hz": residual,
            "slope_error_hz_s": slope,
            "packet": digest(out),
        },
    )


def main():
    from field.score import stations
    from parallax.catalog import SITES
    from parallax.study import pool

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BASE / "work/fullrate.json")
    target = parser.parse_args().out
    if target.exists():
        raise FileExistsError("choose a new receipt path with --out")
    rng = np.random.default_rng(681437)
    bits = "".join(map(str, rng.integers(0, 2, size=77)))
    data = {
        "experiment": "development, full sample rate",
        "rate": 250000,
        "noise_offset_hz": -5300,
        "snr_target_db": -31,
        "injected_pilot_samples": 0,
        "sites": {},
    }
    dest = BASE / "work"
    dest.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="full-rate-", dir=dest, ignore_cleanup_errors=True) as temp:
        directory = Path(temp)
        packets = []
        observations = []
        for i, site in enumerate(SITES):
            path, obs, detail = create(directory, site, i, bits, rng)
            packets.append(path)
            observations.append(obs)
            data["sites"][site] = detail
        command("join", *packets, "-o", directory / "hub")
        d = json.loads((directory / "hub/decision.json").read_bytes())
        command("audit", directory / "hub", *packets)
        if not d.get("diversity", {}).get("passed"):
            raise ValueError("full-rate word lacks a frequency certificate")
        print(
            "Full-rate audit verified the seven receipts and a deletion radius of",
            d["diversity"]["radius"],
            flush=True,
        )
        with pool(1) as sender:
            _, raw, _ = sender.submit(stations, observations).result()
        data.update(
            {
                "transfer_bytes": d["checks"]["bytes"],
                "decision": d["status"],
                "exact": d["bits"] == bits,
                "reencoded": d["checks"]["reencoded"],
                "packet_solo_accepts": sum(r["solo"] for r in d["stations"]),
                "raw_solo_accepts": sum(bool(w) for w in raw["solo_words"]),
                "raw_solo_listed": sum(bits in w for w in raw["solo_lists"]),
                "packet_solo_listed": sum(
                    r.get("found_in_solo_list", False) for r in d["stations"]
                )
                if d["bits"] == bits
                else None,
                "data_branch_same": d["lattice_same"],
                "fixed_same": d["fixed_same"],
                "local_menu_same": d["local_only_same"],
                "omission_same": sum(r.get("omitted_same", False) for r in d["stations"]),
            }
        )
    with target.open("x") as f:
        json.dump(data, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    print("Full-rate decision", data["decision"], "exact", data["exact"], flush=True)
    if not data["exact"] or not data["reencoded"] or data["transfer_bytes"] != 7 * 8192:
        raise RuntimeError("expected full-rate word was not recovered in the transfer budget")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(e.stderr or str(e))
