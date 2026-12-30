"""Offline examples. These signals are wholly simulated and have no archive payload."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from parallax.fec import SYNC
from parallax.inject import add_signal, complex_normal, message
from parallax.samples import RATE, Block, N


def example(scenario="joint", seed=160):
    rng = np.random.default_rng(seed)
    b = message(rng)
    other = message(rng)
    blocks = []
    for k in range(7):
        count = (
            1
            if scenario in ("diversion", "pilotless", "jammed", "crowded", "flutter")
            or k in (0, 4)
            else 2
        )
        x = Block(complex_normal(rng, (count, N)).astype("c8"))
        db = -31.0
        if scenario == "split":
            db = -23.0
        if scenario == "outlier" and k == 0:
            db = -22.0
        if scenario == "diversion":
            db = -28.5
        if scenario in ("pilotless", "jammed", "crowded", "flutter"):
            db = -30.5
        bits = (
            other
            if ((scenario == "outlier" and k == 0) or (scenario == "split" and k < 3))
            else b
        )
        dt = 1.12 + rng.normal(scale=0.08)
        freq = 3.58 + rng.normal(scale=0.11)
        slope = -0.005 + rng.normal(scale=0.0015)
        y = (
            add_signal(x, bits, db, rng, dt, freq, slope, 0.16)
            if scenario not in ("noise", "carrier")
            else x
        )
        if scenario in ("pilotless", "jammed", "crowded", "flutter"):
            # Remove the *injected signal* for every pilot. Noise samples
            # stay untouched. No timing information is sent in the mask.
            m = np.isin(np.floor((np.arange(N) / RATE - 3.0 - dt) * 0.75), SYNC)
            y.iq[:, m] = x.iq[:, m]
        if scenario == "diversion":
            # An unrelated local pilot train, with no data, at each site.
            delay = -1.52 + 0.44 * k
            line = add_signal(x, other, -22.5, rng, delay, -8.0 + 1.32 * k, 0.0, 0.13)
            mask = np.isin(np.floor((np.arange(N) / RATE - 3.0 - delay) * 0.75), SYNC)
            y = Block(y.iq + (line.iq - x.iq) * mask)
        if scenario in ("carrier", "jammed"):
            t = np.arange(N) / RATE - 60.0
            slope = 0.0012 * (k - 3) if scenario == "jammed" else 0.0
            line = np.sqrt(12.0 / 256) * np.exp(
                2j * np.pi * (-47.82 * t + 0.5 * slope * t * t + 0.135 * k)
            )
            y = Block((y.iq + line[None]).astype("c8"))
        if scenario in ("crowded", "flutter"):
            # Identical noise, interference and random draws in both examples.
            # Only "crowded" retains the data transmission.
            t = np.arange(N) / RATE - 60
            mix = (y if scenario == "crowded" else x).iq.copy()
            for hz, rate, cycles, power in [
                (-44.7, 0.008, 0.070, 15),
                (21.2, -0.011, 0.054, 10),
            ]:
                phase = 0.59 * np.sin(2 * np.pi * (cycles * t + 0.27 * k))
                phase += (hz + (k - 3) * 0.03) * t + 0.5 * rate * t**2
                mix += np.sqrt(power / 256) * np.exp(2j * np.pi * phase)
            y = Block(mix)
        if scenario == "joint" and k == 2:
            y.iq[:, 43 * RATE : 57 * RATE] = 0
        blocks.append(y)
    return blocks, b


def write_example(directory, scenario, seed):
    """Emit real SigMF files so that the demo uses the deployment path."""
    dest = Path(directory)
    dest.mkdir(parents=True, exist_ok=False)
    blocks, b = example(scenario, seed)
    for j, block in enumerate(blocks):
        name = dest / f"radio-{j + 1:02d}"
        z = block.iq.T.copy()
        if j % 3 == 0:
            dtype = "ci16_le"
            raw = np.clip(np.rint(2048 * z.view("f4")), -32768, 32767).astype("<i2")
        elif j % 3 == 1:
            dtype = "cf32_le"
            raw = z.astype("<c8")
        else:
            dtype = "ci8"
            raw = np.clip(np.rint(21 * z.view("f4")), -127, 127).astype("i1")
        raw.tofile(name.with_suffix(".sigmf-data"))
        metadata = {
            "global": {
                "core:version": "1.2.0",
                "core:sample_rate": RATE,
                "core:datatype": dtype,
                "core:num_channels": len(block.iq),
                "core:description": "Simulated Q65 field demonstration",
            },
            "captures": [{"core:sample_start": 0}],
            "annotations": [],
        }
        if j == 2 and scenario == "joint":
            metadata["annotations"].append(
                {
                    "core:sample_start": 43 * RATE,
                    "core:sample_count": 14 * RATE,
                    "core:label": "gap",
                }
            )
        name.with_suffix(".sigmf-meta").write_text(json.dumps(metadata, indent=2) + "\n")
    return b
