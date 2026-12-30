import json
from pathlib import Path

import numpy as np
import pytest

from parallax import catalog, challenge, decisions
from parallax.corpus import DEV, N_TRIALS, offsets
from parallax.fusion import receive
from parallax.inject import complex_normal, message, scene
from parallax.protocol import LEVELS, TRIALS, cases, families
from parallax.render import display
from parallax.samples import Block, N
from parallax.station import analyze
from parallax.wire import pack, unpack


def test_splits():
    groups = ["cal", "off", "inject", "line", "uncoded"]
    assert sum(len(list(cases(k))) for k in groups) == TRIALS == 1714
    assert len(set(families())) == len(list(families())) == 69
    bins = [set(x.band for x in cases(g)) for g in groups]
    assert bins[-1] == bins[-2]
    assert len(set.union(*bins)) == N_TRIALS == sum(map(len, bins[:-1]))
    assert len(LEVELS) == 9
    f = offsets()
    assert len(f) == N_TRIALS and min(np.diff(sorted(f))) >= 204
    assert min(abs(f - 1000)) >= 3300
    assert all(min(abs(f - v)) >= 300 for v in DEV)


def test_seeds():
    exams = list(cases("inject"))
    distinct = {challenge.hidden(b"test", case) for case in exams}
    assert len(distinct) == 128
    assert all(len(bits) == 77 for bits in distinct)
    assert challenge.hidden(b"other", exams[0]) not in distinct


def test_display_free_text():
    chars = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-./?"
    x = 0
    for ch in "RADIO CHECK".rjust(13):
        x = x * 42 + chars.index(ch)
    assert display(f"{x:071b}000000") == "RADIO CHECK"
    assert display("1" * 77) is None
    with pytest.raises(ValueError):
        display("0" * 78)


def test_gate_tail():
    assert decisions.cutoff(list(range(199))) == 197
    assert decisions.rank_p(list(range(199)), 198) == 0.01
    assert decisions.rank_p(list(range(199)), 197) > 0.01
    assert decisions.rank_p([3.0] * 199, 3.0) == 1
    assert decisions.rank_p([3.0] * 199, 4.0) == 0.005


def test_full_packet_on_anonymous_samples():
    rng = np.random.default_rng(47015)
    b = message(rng)
    blocks = [Block(complex_normal(rng, (2, N)).astype("c8")) for _ in range(7)]
    reports = [analyze(a).report for a in scene(blocks, b, -30.0, rng)]
    data = [pack(r) for r in reports]
    got = receive(data)
    assert got.word.bits == b
    assert got.evidence == pytest.approx(sum(got.contributions))
    assert len(got.contributions) == 7
    assert all(abs(sum(v) - 1) < 1.0e-6 for v in got.posterior)
    assert receive(list(reversed(data))).word.bits == b


def test_header_and_input_eligibility():
    allowed = catalog.allowed()
    pins = json.loads((catalog.ROOT / "protocol/streams.json").read_bytes())
    assert len(set(pins.values())) == 26
    assert sorted(map(catalog.data_path, allowed)) == sorted(pins)
    assert all(len(bytes.fromhex(h)) == 32 for h in pins.values())
    with pytest.raises(ValueError):
        catalog.paths("1158", "unlisted")
    with pytest.raises(ValueError):
        catalog.paths("1150", "wsrt")
    with pytest.raises(ValueError):
        catalog.fetch_one(Path("."), "other/not_allowlisted.sigmf-data")
    m = catalog.projected(catalog.HEADERS[allowed[0]])
    m["global"]["core:sample_rate"] = 12000
    with pytest.raises(ValueError):
        catalog.sanitize(m)
    m = catalog.projected(catalog.HEADERS[allowed[0]])
    m["captures"] *= 2
    with pytest.raises(ValueError):
        catalog.sanitize(m)


def test_no_signal_and_packet_reserved_area():
    import struct
    import zlib

    rng = np.random.default_rng(6483)
    b = Block(complex_normal(rng, (1, N)).astype("c8"))
    rep = analyze(b).report
    for width in (1, 2, 4, 8):
        q = bytearray(pack(rep, width))
        q[120] = 1
        q[124:128] = bytes(4)
        struct.pack_into("<I", q, 124, zlib.crc32(q))
        with pytest.raises(ValueError, match="reserved"):
            unpack(bytes(q))


def test_quiet_erasures():
    rng = np.random.default_rng(16832)
    x = complex_normal(rng, (1, N)).astype("c8")
    x[:, : 65 * 192] = 0
    local = analyze(Block(x))
    assert local.report.nlive < 35
    for state in unpack(pack(local.report)).states:
        assert not np.any(state.ll[:29])
