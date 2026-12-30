"""An earlier, time-disjoint receiver window for the final stress test."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from parallax.catalog import EPOCHS, FS, HEADERS, IQ, ROOT, SITES, data_path, digest, paths
from parallax.corpus import check_files
from parallax.freeze import write
from parallax.front import channelize
from parallax.samples import Block, N

BASE = ROOT / "work/diversity-noise"
OFFSETS = np.random.default_rng(603103).permutation(
    np.r_[np.arange(-97000, -14500, 384), np.arange(44000, 95000, 384)]
)[:299]
ONSET = 128.0


def prepare(iq=IQ):
    """Each frequency has one epoch. No astronomical target is projected."""
    if len(OFFSETS) != 299 or min(np.diff(np.sort(OFFSETS))) < 384:
        raise ValueError("bad band plan")
    inventory = json.loads((ROOT / "protocol/streams.json").read_bytes())
    inputs = set()
    for parity, epoch in enumerate(EPOCHS):
        selected = OFFSETS[parity::2]
        folder = BASE / epoch
        folder.mkdir(exist_ok=True, parents=True)
        for site in SITES:
            files = paths(epoch, site)
            hashes = check_files(iq, epoch, site)
            if hashes != [inventory[data_path(f)] for f in files] or inputs.intersection(
                hashes
            ):
                raise ValueError("changed or duplicate recording")
            inputs.update(hashes)
            for f in files:
                if any(
                    a / FS < 245.125 and (a + n) / FS > 124.875 for a, n in HEADERS[f]["gaps"]
                ):
                    raise ValueError("unexpected gap in reserved period")
            out = folder / (site + ".npy")
            marker = out.with_suffix(".json")
            receipt = {
                "inputs": hashes,
                "source": digest(Path(__file__)),
                "offsets": selected.tolist(),
            }
            if marker.exists():
                if json.loads(marker.read_bytes()) != {**receipt, "output": digest(out)}:
                    raise ValueError("changed pre-echo bank")
                print("verified", epoch, site, flush=True)
                continue
            temp = out.with_suffix(".partial")
            cube = np.lib.format.open_memmap(
                temp, mode="w+", dtype="<c8", shape=(len(selected), len(files), N)
            )
            for j, m in enumerate(files):
                raw = np.memmap(iq / data_path(m), mode="r", dtype="<i2").reshape(-1, 2)
                cube[:, j] = channelize(raw, ONSET, np.zeros(4), selected)
            if not np.isfinite(cube).all() or np.min(cube.std(axis=2)) <= 0:
                raise ValueError("invalid receiver noise bank")
            cube.flush()
            del cube
            temp.replace(out)
            write(marker, {**receipt, "output": digest(out)})
            print("prepared", epoch, site, len(selected), flush=True)
    if len(inputs) != 26:
        raise ValueError("incomplete input set")


def read(site, j, dual):
    if site not in SITES or not 0 <= j < len(OFFSETS):
        raise ValueError("invalid noise selection")
    path = BASE / EPOCHS[j % 2] / (site + ".npy")
    x = np.load(path, mmap_mode="r", allow_pickle=False)[j // 2]
    return Block((x if dual else x[:1]).copy())


if __name__ == "__main__":
    prepare()
