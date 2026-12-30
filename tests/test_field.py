import json
import struct
import zlib
from types import SimpleNamespace

import numpy as np
import pytest

from field.array import _decision, _evaluate, join
from field.dashboard import report
from field.packet import CRC, _encode, _recover, read, send
from parallax.samples import Block, N


def fixture(count=1, seed=68414):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((count, N, 2)).astype("f4").view("c8").reshape(count, N)
    x[:, 5000:7000] = 0
    return Block(x)


@pytest.mark.parametrize("count", [1, 2])
def test_transport_round_trip_and_loss(count):
    block = fixture(count)
    frame = send(block, "same")
    assert len(frame) == 8192
    got = read(frame)
    assert got.tag == block.tag and got.original_feeds == count
    assert not got.bank.live[5000:7000].any()
    assert len(got.hints) == 6
    assert b"same" not in frame[:272]
    with pytest.raises(ValueError, match="transport checksum"):
        read(frame[:-1] + bytes([frame[-1] ^ 1]))
    with pytest.raises(ValueError, match="8192"):
        read(frame[:-2])
    forged = bytearray(frame)
    forged[211] = 1
    forged[CRC : CRC + 4] = bytes(4)
    struct.pack_into("<I", forged, CRC, zlib.crc32(forged))
    with pytest.raises(ValueError, match="format"):
        read(forged)


def test_an_8192_byte_report_does_not_remove_phase():
    t = np.arange(N) / 192.0
    for i in (1, 2):
        x = np.exp(2j * np.pi * np.asarray([-54.125, 56.75][:i])[:, None] * t).astype("c8")
        y = _recover(_encode(x, np.ones(960, dtype=bool)), i)
        for a, b in zip(x, y):
            assert np.argmax(abs(np.fft.fft(a))) == np.argmax(abs(np.fft.fft(b)))
            assert abs(np.vdot(a, b)) / (np.linalg.norm(a) * np.linalg.norm(b)) > 0.81


def test_mixed_events_and_reissued_feed():
    x = fixture(2)
    a = send(x, "a")
    b = send(fixture(1, 917), "b")
    with pytest.raises(ValueError, match="events"):
        join([a, b])
    with pytest.raises(ValueError, match="duplicate"):
        join([a, send(Block(x.iq[:1]), "a")])


def test_support_cap_and_one_vote_per_radio():
    b = "0" * 77
    data = np.full((3, 63, 64), 2.5)
    # Three mutually exclusive estimates of one observation remain one.
    a = _evaluate([b], [data], [np.array([0.1, 0.35, 0.55])])[b]
    assert np.allclose(a["evidence"], [157.5]) and a["votes"] == [43.0]

    def blank():
        return SimpleNamespace(word=None)

    empty = [blank() for _ in range(7)]
    s = {"x": {"score": 129.0, "support": {0, 1, 2}}}
    assert _decision(s, empty, empty)[0] == "insufficient support"
    s["y"] = {"score": 81.0, "support": {3, 4, 5, 6}}
    assert _decision(s, empty, empty)[0] == "conflicting messages"
    s = {"x": {"score": 90.0, "support": {0, 1, 2, 3, 4, 5, 6}}}
    s["y"] = {"score": 81.0, "support": {1, 2, 3, 4, 5, 6}}
    assert _decision(s, empty, empty)[0] == "ambiguous list"
    del s["y"]
    assert _decision(s, empty, empty)[1] == "x"


def test_report_escapes_untrusted_text_and_checks_costs():
    data = {
        "bits": None,
        "checks": {"packets": 2, "bytes": 16384},
        "text": "</script><script>bad()",
        "stations": [{"slots": "p" * 85}] * 2,
    }
    html = report(data)
    assert "<script>bad()" not in html and "__EVIDENCE__" not in html
    obj = html.split('id="data">')[1].split("</script>")[0]
    assert json.loads(obj) == data
    data["checks"]["bytes"] = 1024
    with pytest.raises(ValueError, match="transfer"):
        report(data)
