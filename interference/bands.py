"""Unscored 11:51 slices at the frequency offsets of the 11:58 supplement."""

import json
from pathlib import Path

import numpy as np

from field.corpus import OFFSETS
from parallax.catalog import IQ, ROOT, SITES, data_path, digest, paths
from parallax.corpus import check_files, offsets
from parallax.freeze import write
from parallax.front import channelize, predict, valid_times
from parallax.samples import Block, N

ROOT_BAND = ROOT / "work/interference-noise"
EPOCH = "1151"


def prepare(iq=IQ):
    assert len(OFFSETS) == 144 and min(np.diff(np.sort(OFFSETS))) >= 204
    if min(abs(OFFSETS[:, None] - offsets()).ravel()) < 200:
        raise ValueError("band overlap")
    inventory = json.loads((ROOT / "protocol/streams.json").read_bytes())
    ROOT_BAND.mkdir(exist_ok=True, parents=True)
    inputs = set()
    for site in SITES:
        files = paths(EPOCH, site)
        out = ROOT_BAND / (site + ".npy")
        marker = out.with_suffix(".json")
        hashes = check_files(iq, EPOCH, site)
        if hashes != [inventory[data_path(m)] for m in files] or inputs.intersection(hashes):
            raise ValueError("source mismatch")
        inputs.update(hashes)
        receipt = {
            "inputs": hashes,
            "offsets": list(map(int, OFFSETS)),
            "source": digest(Path(__file__)),
        }
        if marker.exists():
            if json.loads(marker.read_bytes()) != {**receipt, "output": digest(out)}:
                raise ValueError("unverified channel bank")
            print("verified noise", site, flush=True)
            continue
        st, coefs = predict(EPOCH, site)
        temp = out.with_suffix(".partial")
        bank = np.lib.format.open_memmap(
            temp, mode="w+", shape=(len(OFFSETS), len(files), N), dtype="<c8"
        )
        for k, m in enumerate(files):
            raw = np.memmap(iq / data_path(m), mode="r", dtype="<i2").reshape(-1, 2)
            bank[:, k] = channelize(raw, st, coefs, OFFSETS)
        bank[:, :, ~valid_times(EPOCH, site)] = 0
        if not np.isfinite(bank).all() or np.min(bank.std(axis=-1)) <= 0:
            raise ValueError("bad subband")
        bank.flush()
        del bank
        temp.replace(out)
        write(marker, {**receipt, "output": digest(out)})
        print("prepared noise", site, flush=True)


def read(site, index):
    if site not in SITES or not 0 <= index < len(OFFSETS):
        raise ValueError("bad observation")
    return Block(
        np.load(ROOT_BAND / (site + ".npy"), mmap_mode="r", allow_pickle=False)[index].copy()
    )


if __name__ == "__main__":
    prepare()
