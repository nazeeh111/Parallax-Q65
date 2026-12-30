"""Auxiliary validation bands. Exclude the entire main experiment frequency bank."""

import json

import numpy as np

from parallax.catalog import IQ, ROOT, SITES, data_path, digest, paths
from parallax.corpus import check_files, offsets
from parallax.freeze import write
from parallax.front import channelize, predict, valid_times
from parallax.samples import Block, N

DEST = ROOT / "work/field-noise"
OFFSETS = np.random.default_rng(88102).permutation(
    np.r_[np.arange(-125000, -110250, 204), np.arange(45060, 60360, 204)]
)[:144]


def prepare(root=IQ):
    if np.min(np.abs(OFFSETS[:, None] - offsets())) < 200:
        raise ValueError("overlap with primary trial")
    assert len(OFFSETS) == 144 and min(np.diff(np.sort(OFFSETS))) >= 204
    DEST.mkdir(parents=True, exist_ok=True)
    for site in SITES:
        ep = "1158"
        out = DEST / (site + ".npy")
        marker = out.with_suffix(".json")
        sources = check_files(root, ep, site)
        frozen = json.loads((ROOT / "protocol/streams.json").read_text())
        if sources != [frozen[data_path(m)] for m in paths(ep, site)]:
            raise ValueError("input checksum failed")
        if marker.exists():
            meta = json.loads(marker.read_bytes())
            if meta != {"inputs": sources, "sha256": digest(out), "offsets": OFFSETS.tolist()}:
                raise ValueError("inconsistent channel bank")
            continue
        st, c = predict(ep, site)
        tmp = out.with_suffix(".partial")
        bank = np.lib.format.open_memmap(
            tmp, mode="w+", dtype="<c8", shape=(len(OFFSETS), len(sources), N)
        )
        for j, m in enumerate(paths(ep, site)):
            r = np.memmap(root / data_path(m), mode="r", dtype="<i2").reshape(-1, 2)
            bank[:, j] = channelize(r, st, c, OFFSETS)
        bank[:, :, ~valid_times(ep, site)] = 0
        floor = np.std(bank, axis=2)
        if not np.all(np.isfinite(floor) & (floor > 0)):
            raise ValueError("bad band")
        print(site, np.quantile(floor, [0, 0.5, 1]).round(2), flush=True)
        bank.flush()
        del bank
        tmp.replace(out)
        write(marker, {"inputs": sources, "sha256": digest(out), "offsets": OFFSETS.tolist()})


def noise(site, index):
    if site not in SITES or not 0 <= index < len(OFFSETS):
        raise ValueError("unknown test")
    return Block(
        np.load(DEST / (site + ".npy"), mmap_mode="r", allow_pickle=False)[index].copy()
    )


if __name__ == "__main__":
    prepare()
