"""Structural tests for blinding, proposal gates and case resumption."""

from unittest.mock import patch

import numpy as np
import pytest

from parallax import study
from parallax.catalog import SITES
from parallax.decisions import decision, members, solo_conflicts
from parallax.experiment import trial
from parallax.freeze import write
from parallax.protocol import Case, families
from parallax.samples import Block, N
from parallax.wire import DESC, PRE, size


def test_all_transfer_costs():
    assert PRE.size == 26 and 28 + 4 * DESC.size == 124
    assert [
        size(b, n) for b, n in [(1, 2), (2, 2), (1, 4), (4, 2), (2, 4), (8, 2), (4, 4)]
    ] == [1136, 2144, 2144, 4160, 4160, 8192, 8192]
    for config in ((1, 5), (8, 4), (6, 2), (0, 1)):
        with pytest.raises(ValueError):
            size(*config)


def test_individual_veto():
    k = "1/four4"
    raw = {k: {"word": {"bits": "reference"}}, "1-omit/four4": {"word": {"bits": "reference"}}}
    for site in SITES:
        raw["1/solo-" + site] = {"word": None, "converged": [], "listed": []}
    assert not solo_conflicts(k, raw)
    raw["1/solo-lovell"]["listed"] = ["reference"]
    assert solo_conflicts(k, raw) == ["lovell"]
    assert not solo_conflicts("1-omit/four4", raw)
    raw["1/solo-wsrt"]["converged"] = ["other"]
    assert solo_conflicts("1-omit/four4", raw) == ["wsrt"]
    assert members("1-omit/four4", SITES) == ["1158/" + s for s in SITES if s != "lovell"]


def test_distinguish_pilot_and_decode():
    key = "0/four4"
    cut = {"sync": {key: 13}, "candidate": {key: 30}, "family_sync": 10, "family_candidate": 61}
    row = {"sync": 150, "word": None, "best_score": 54}
    assert decision(key, row, cut) == dict(
        local_detection=True, detection=True, matched=True, decode=False
    )
    row.update(sync=0, word={"bits": "reference"}, best_score=80)
    assert decision(key, row, cut) == dict(
        local_detection=False, detection=False, matched=True, decode=True
    )


def test_resume_detects_tampering(tmp_path):
    record = {k: {} for k in families() if "solo" not in k and "average" not in k}
    for i in range(len(SITES)):
        record["0/solo" + str(i)] = {}
        record["1/solo" + str(i)] = {}
        record["both/average" + str(i)] = {}
    case = Case("cal", 4)
    with patch.object(study, "commitment", return_value={"sha256": "nonce"}):
        obj = study.score_record(case, "test", list(SITES), (record, [[{}] * 7] * 2, 0.4))
        f = study.filename(tmp_path, case)
        write(f, obj)
        assert study.load(tmp_path, case, "test") == obj
        obj["scores"]["0/solo-wsrt"]["foo"] = 1
        write(f, obj)
        with pytest.raises(ValueError, match="changed"):
            study.load(tmp_path, case, "test")
    with pytest.raises(ValueError, match="mismatch"):
        study.validate(obj, case, "foreign")


def test_repeat_reuse_blocked():
    rng = np.random.default_rng(89)
    epoch = [Block(rng.standard_normal((1, N)).astype("c8")) for _ in range(7)]
    with pytest.raises(ValueError, match="duplicate"):
        trial([epoch, epoch], 3)
