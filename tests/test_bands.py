import json
from types import SimpleNamespace

import numpy as np
import pytest

from blind.bands import create, frequencies, prepare
from blind.core import checksum, load, manifest, name
from field.options import numeric_options
from field.packet import read
from field.sigmf import Pass


@pytest.mark.parametrize("invalid", ["0,800", "-355,-340", "-400,400,800", "400,400", "1,NaN"])
def test_bands_protect_the_event_and_neighbours(invalid):
    with pytest.raises(ValueError):
        frequencies(invalid)
    assert frequencies("512,-512,256,-256") == (512, -512, 256, -256)
    assert list(numeric_options(["--offsets", "-512,512", "--drift", "-2e-3"])) == [
        "--offsets=-512,512",
        "--drift=-2e-3",
    ]


def noise(directory, station, seed):
    raw = np.random.default_rng(seed).integers(-4000, 4000, (120 * 2048, 2), dtype="<i2")
    raw.tofile(directory / f"{station}.sigmf-data")
    doc = {
        "global": {
            "core:sample_rate": 2048,
            "core:datatype": "ci16_le",
            "core:description": "private observing details",
        },
        "captures": [
            {
                "core:sample_start": 0,
                "core:datetime": "2026-01-15T00:00:01Z",
                "core:frequency": 1260000048,
            }
        ],
    }
    (directory / f"{station}.sigmf-meta").write_text(json.dumps(doc))


def test_whole_source_reuse_and_band_edges_fail_before_trial(tmp_path):
    noise(tmp_path, "r1", 42)
    noise(tmp_path, "r2", 42)
    with pytest.raises(ValueError, match="more than once"):
        prepare(tmp_path, Pass(), (-512, 512))
    with pytest.raises(ValueError, match=r"radio 1 at \+1000"):
        prepare(tmp_path, Pass(), (-512, 1000))


def test_evaluator_keeps_source_mapping_out_of_packet_export(tmp_path):
    noise(tmp_path, "one", 185)
    noise(tmp_path, "two", 187)
    trial = tmp_path / "trial"
    opts = SimpleNamespace(
        folder=tmp_path,
        out=trial,
        start=3.0,
        tone_hz=-48.0,
        drift=-0.0002,
        curvature=0.00001,
        db=-30,
        invert=False,
        offsets="-512,512",
        arrival="2026-01-15T00:00:04Z",
        carrier_hz=1260000000,
        pilotless=True,
        check=True,
    )
    create(opts)
    assert not trial.exists()
    opts.check = False
    create(opts)
    key = load(trial / "private-answers.json")
    public = trial / "packets"
    plan = manifest(public)
    assert plan["commitment"] == checksum(key)
    assert sorted(key["offsets_hz"]) == [-512, 512]
    assert sum(r["truth"] is None for r in key["labels"]) == 1
    assert not set(plan).intersection({"offsets_hz", "seed", "labels", "input"})
    events = []
    for i in range(2):
        packets = [(public / name(i, j)).read_bytes() for j in (0, 1)]
        assert all(b"private observing details" not in p for p in packets)
        a, b = map(read, packets)
        assert a.tag != b.tag and a.event == b.event
        events.append(a.event)
    assert len(set(events)) == 2
    with pytest.raises(ValueError, match="new challenge"):
        create(opts)
