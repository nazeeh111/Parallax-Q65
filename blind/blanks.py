"""Four measured development windows for a hands-on two-party rehearsal.

The signal bands used for the historical study and field trial are excluded.
A fresh random message does not turn these development bands into new data.
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from parallax.catalog import ROOT, SITES, data_path, digest, paths, validate_pair
from parallax.front import channelize, predict, valid_times
from parallax.samples import RATE

from .core import require
from .make import build

BANDS = (-7100, -5300, 6100, 7900)


def materialize(root: Path, base: Path):
    inventory = json.loads((ROOT / "protocol/streams.json").read_bytes())
    folders = [base / str(i) for i in range(len(BANDS))]
    for directory in folders:
        directory.mkdir(mode=0o700)
    metadata = {
        "global": {
            "core:datatype": "cf32_le",
            "core:sample_rate": RATE,
            "core:version": "1.2.0",
        },
        "captures": [{"core:sample_start": 0}],
        "annotations": [],
    }
    fingerprints = set()
    for j, site in enumerate(SITES):
        ep = "1158"
        meta = paths(ep, site)[0]
        validate_pair(root, meta)
        key = data_path(meta)
        data = root / key
        actual = digest(data)
        require(
            actual == inventory[key] and actual not in fingerprints, "changed or repeated input"
        )
        fingerprints.add(actual)
        raw = np.memmap(data, mode="r", dtype="<i2").reshape(-1, 2)
        samples = channelize(raw, *predict(ep, site), BANDS)
        samples[:, ~valid_times(ep, site)] = 0
        for directory, series in zip(folders, samples, strict=True):
            output = directory / f"radio-{j:02d}.sigmf-data"
            with output.open("xb") as f:
                series.astype("<c8").tofile(f)
            with output.with_suffix(".sigmf-meta").open("x") as f:
                json.dump(metadata, f)
        print("Prepared development channels for radio", j + 1, flush=True)
    return folders


def practice(iq, out, db, pilotless):
    require(not out.exists(), "choose a new challenge directory")
    cache = ROOT / "work"
    cache.mkdir(exist_ok=True)
    print("Practice only. Four previously used noise bands, fresh messages.")
    with TemporaryDirectory(prefix="exercise-", dir=cache, ignore_cleanup_errors=True) as tmp:
        folders = materialize(iq, Path(tmp))
        build(folders, out, db, pilotless)
