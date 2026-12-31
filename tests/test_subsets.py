"""Independent counting and isolation checks for the post-recovery diagnostic."""

import hashlib
import json
from copy import deepcopy
from itertools import combinations

import pytest

from analysis import cover, subsets
from analysis.verify import ROOT


def published():
    html = (ROOT / "docs/subsets.html").read_text()
    data = json.loads(html.split('id="data" type="application/json">')[1].split("</script>")[0])
    return html, data


def test_every_group_and_the_unique_drop_are_in_the_published_example():
    html, data = published()
    sample = cover.trial()
    assert html == subsets.render(data)
    assert cover.cover(sample).svg() == (ROOT / "docs/array.svg").read_text()
    assert data["case"] == sample["replication"]["case"]
    assert data["packet_digest"] == sample["replication"]["comparison"]["packet_digest"]
    assert sample["bits"] not in html and "default-src 'none'" in html
    by_mask = {r["mask"]: r for r in data["rows"]}
    assert len(by_mask) == len(data["rows"]) == 127
    hits = set()
    for k, expected in enumerate([0, 0, 6, 21, 20, 7, 1], 1):
        groups = list(combinations(range(1, 8), k))
        for group in groups:
            row = by_mask[sum(2 ** (n - 1) for n in group)]
            assert row["outcome"] != "other"
            if row["outcome"] == "same":
                hits.add(frozenset(group))
        assert data["counts"][k - 1] == [expected, len(groups)]
        assert sum(len(s) == k for s in hits) == expected
    drops = [
        (s, i) for s in hits for i in range(1, 8) if i not in s and s.union({i}) not in hits
    ]
    assert drops == [(frozenset({2, 3, 7}), 5)]
    assert by_mask[70]["top_score"] == 78.637236
    assert by_mask[86]["top_score"] == 65.740463
    assert data["losses"] == 1 and data["minimum"] == 3
    for key, field in (
        ("top_score", "score"),
        ("calls", "attempts"),
        ("assignments", "assignments"),
        ("proposals", "unique_verified_proposals"),
    ):
        source = sample if key == "top_score" else sample["checks"]
        assert by_mask[127][key] == round(source[field], 6)


def test_recovery_is_compared_after_search_and_never_promoted():
    assert subsets.compare_row({}, None, "a") == {"outcome": "withheld"}
    assert subsets.compare_row({}, "b", "a") == {"outcome": "other"}
    assert subsets.compare_row({}, "a", "a") == {"outcome": "same"}
    with pytest.raises(ValueError, match="no full-array recovery"):
        subsets.study([b"PHQ1" + bytes(8188)] * 3, {"bits": None}, None)
    with pytest.raises(ValueError, match="waveform"):
        subsets.study([b"PLX2" + bytes(8188)] * 3, {}, None)
    for n in (1, 8):
        with pytest.raises(ValueError, match="seven"):
            subsets.groups(n)


def test_only_selected_packets_and_version_cross_each_worker_boundary():
    from concurrent.futures import Future

    sample = cover.trial()
    inputs = [b"PHQ1" + bytes([k]) * 8188 for k in range(7)]
    for r, packet in zip(sample["stations"], inputs, strict=True):
        r["packet_sha256"] = hashlib.sha256(packet).hexdigest()
    called = []

    class Pool:
        def submit(self, worker, packets, version):
            assert worker is subsets.refit and version is True
            called.append(tuple(packets))
            item = Future()
            item.set_result(({"status": "insufficient support"}, None))
            return item

    result = subsets.study(inputs, sample, Pool(), historical=True)
    expected = {s for k in range(2, 7) for s in combinations(inputs, k)}
    assert len(called) == len(expected) == 119 and set(called) == expected
    assert result["minimum"] == 7 and result["losses"] == 0
    assert sample["bits"] not in json.dumps(result)
    with pytest.raises(ValueError, match="packet changed"):
        subsets.study(inputs[::-1], sample, Pool(), historical=True)
    sample["checks"]["crc12"][1] ^= 1
    with pytest.raises(ValueError, match="checksum"):
        subsets.study(inputs, sample, Pool(), historical=True)
    assert len(called) == 119


def test_chart_rejects_missing_duplicate_and_misread_rows():
    _, d = published()
    for index, field, wrong in ((0, "mask", 2), (-1, "top_score", 12), (10, "proposals", -5)):
        changed = deepcopy(d)
        changed["rows"][index][field] = wrong
        with pytest.raises(ValueError):
            subsets.validate(changed)
    with pytest.raises(ValueError):
        subsets.validate(dict(d, rows=d["rows"][1:]))
    with pytest.raises(ValueError):
        subsets.validate(dict(d, losses=3))
    assert "<script>alert" not in subsets.render(dict(d, case="</script><script>alert(1)"))


def test_every_possible_three_radio_outcome_including_nonmonotone():
    for key in range(64):
        rows = {
            m: {"outcome": "same" if m == 7 or key & (1 << (m - 1)) else "other"}
            for m in range(1, 8)
        }
        _, minimum, losses = subsets.describe(3, rows)
        assert minimum == min(m.bit_count() for m, r in rows.items() if r["outcome"] == "same")
        assert losses == max(
            k
            for k in range(3)
            if all(r["outcome"] == "same" for m, r in rows.items() if 3 - m.bit_count() <= k)
        )
