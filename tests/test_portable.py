from __future__ import annotations

from copy import deepcopy

import pytest

from blind.core import (
    PIN,
    VERSION,
    checksum,
    digest,
    manifest,
    name,
    procedure,
    save,
    signed,
    unpack,
)
from blind.grade import evaluate
from blind.make import anonymous, verify_unique
from parallax import fec


def items():
    code = "10" * 38 + "1"
    key = {
        "labels": [{"truth": code}, {"truth": None}],
        "db": -30.0,
        "without_pilots": True,
        "seed": "fixture",
    }
    plan = {
        "receiver": PIN,
        "procedure": procedure(),
        "format": VERSION,
        "radios": 2,
        "files": [["a", "b"], ["c", "d"]],
        "commitment": checksum(key),
    }
    session = checksum(plan)
    base = {"challenge": session, "veto": False, "attempts": 52, "assignments": 2661, "solo": 0}
    submission = {
        "challenge": session,
        "rows": [
            dict(
                base,
                trial=0,
                status="recovered",
                bits=code,
                crc=list(fec.crc(fec.unpack(code))),
            ),
            dict(base, trial=1, status="insufficient support", bits=None, crc=None),
        ],
    }
    return plan, key, submission


def test_bound_verdict_and_controls():
    plan, key, submission = items()
    original = evaluate(plan, key, submission)
    assert original["exact"]["hits"] == 1 and original["null_release"]["hits"] == 0
    submission["rows"][1] = dict(submission["rows"][0], trial=1)
    assert evaluate(plan, key, submission)["null_release"]["hits"] == 1
    submission["rows"][0]["veto"] = True
    assert evaluate(plan, key, submission)["exact_without_packet_solo"]["hits"] == 0
    assert original["exact"]["hits"] == 1


def test_precommit_tamper_missing_miss_and_crc():
    plan, key, submission = items()
    with pytest.raises(ValueError, match="precommit"):
        evaluate(plan, dict(key, db=-28), submission)
    with pytest.raises(ValueError, match="including misses"):
        evaluate(plan, key, dict(submission, rows=submission["rows"][:1]))
    invalid = deepcopy(submission)
    invalid["rows"][0]["crc"][0] ^= 1
    with pytest.raises(ValueError, match="checksum"):
        evaluate(plan, key, invalid)
    invalid = deepcopy(submission)
    invalid["rows"][1]["assignments"] = 10**9
    with pytest.raises(ValueError, match="cost"):
        evaluate(plan, key, invalid)
    reversed_order = deepcopy(submission)
    reversed_order["rows"].reverse()
    with pytest.raises(ValueError, match="ordering"):
        evaluate(plan, key, reversed_order)
    wrong = signed(submission)
    wrong["content"]["rows"][0]["veto"] = True
    with pytest.raises(ValueError, match="checksum"):
        unpack(wrong)


def test_changed_or_duplicate_input(tmp_path):
    plan, _, _ = items()
    for i in (0, 1):
        for j in (0, 1):
            b = (
                b"PHQ1" + bytes(4) + bytes([1 + 2 * i + j]) * 8 + bytes(8) + bytes([i]) * 8
            ).ljust(8192, b"\0")
            plan["files"][i][j] = digest(b)
            (tmp_path / name(i, j)).write_bytes(b)
    save(tmp_path / "manifest.json", signed(plan))
    assert manifest(tmp_path) == plan
    (tmp_path / name(0, 1)).write_bytes(b"x" * 8192)
    with pytest.raises(ValueError, match="changed packet"):
        manifest(tmp_path)
    seen = set()
    verify_unique(seen, b"1" * 8 + bytes(8))
    with pytest.raises(ValueError, match="more than once"):
        verify_unique(seen, b"1" * 8 + b"2" * 8)


def test_feed_aliases_detect_reuse_without_exposing_known_sources():
    a, b = b"1" * 8, b"2" * 8
    key = b"3" * 32
    pair = anonymous(a + b, key)
    assert pair == anonymous(b + a, key)
    assert pair != anonymous(a + b, b"4" * 32)
    one = anonymous(a + bytes(8), key)
    assert one[:8] in (pair[:8], pair[8:]) and one[8:] == bytes(8)
    assert a not in pair and b not in pair


def test_cold_replay_rejects_even_a_resigned_incorrect_submission(monkeypatch, tmp_path):
    from blind import solve

    plan, _, original = items()
    corrupted = deepcopy(original)
    corrupted["rows"][0]["veto"] = True
    target = tmp_path / "return.json"
    save(target, signed(corrupted))
    visited = []

    def decide(_, session, index, packets):
        visited.append(index)
        return original["rows"][index]

    monkeypatch.setattr(solve, "decision", decide)
    monkeypatch.setattr(solve, "manifest", lambda folder: plan)
    # Permit the isolated stub in this process, where test collection has
    # already loaded both sides. Production uses standalone CLI processes.
    from types import SimpleNamespace

    monkeypatch.setattr(solve, "sys", SimpleNamespace(modules={}))
    with pytest.raises(ValueError, match="differs in cases"):
        solve.recheck(tmp_path, target)
    assert visited == [0, 1]
