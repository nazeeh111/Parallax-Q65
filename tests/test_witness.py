"""Replicate individual post-seal cases without exposing answers to station code."""

import csv
import gzip
import json
import math

import pytest

from analysis.certificates import predicted
from analysis.verify import ROOT
from analysis.witness import differences, select, station_detail
from field.dashboard import report


def test_named_cases_are_exact_and_cannot_request_other_files():
    assert select([]) == [("faint-000", "faint", 0)]
    assert len(select(["faint-003", "noise-143", "split-000"])) == 3
    for cases in (
        ["pilotless-064"],
        ["noise-144"],
        ["../faint-000"],
        ["archive"],
        ["faint-000"] * 2,
    ):
        with pytest.raises(ValueError):
            select(cases)


def test_exact_including_abstentions_and_all_computational_fields():
    grade = {"verdict": "insufficient support", "margin": None, "attempts": 100, "points": 13.0}
    row = {"verdict": "insufficient support", "margin": "", "attempts": "100", "points": "13.0"}
    assert not differences(row, grade)
    assert differences(row, dict(grade, attempts=101, margin=1)) == ["attempts", "margin"]
    with pytest.raises(ValueError, match="schema"):
        differences(row, dict(grade, extra=True))


def test_per_station_fields_keep_rejected_proposals_out():
    raw = {"solo_words": [None], "solo_converged": [[]], "solo_lists": [["private"]]}
    ctx = dict(raw, local_menus=[[(0.0, -0.5)]])
    result = {"stations": [{"selected": {"offset_s": 0.9, "frequency_hz": 0.0}}]}
    r = {"result": result, "audit": ctx, "raw": raw}
    row = station_detail(r, [(0, 0)], "private")[0]
    assert row["local_menu_near"] and not row["selected_near"]
    assert row["packet_target_listed"] and row["raw_target_listed"]
    assert "private" not in str(row)
    no_target = station_detail(r, [], None)[0]
    assert no_target["selected_near"] is None and no_target["raw_target_listed"] is None


def test_standalone_report_matches_published_field_record_and_codeword():
    for example in ("example", "faint-000"):
        html = (ROOT / "docs" / f"{example}.html").read_text()
        data = json.loads(html.split('id="data">', 1)[1].split("</script>", 1)[0])
        assert report(data) == html
        assert data["checks"]["packets"] == 7 and data["checks"]["bytes"] == 57344
        if example == "example":
            assert data["simulation"] == "pilotless" and data["diversity"]["radius"] == 14
            continue
        record = data["replication"]
        assert not record["mismatches"] and record["case"] == example
        with (ROOT / "results/field.csv").open(newline="") as f:
            row = next(r for r in csv.DictReader(f) if r["case"] == example)
        assert not differences(row, record["comparison"])
        with gzip.open(ROOT / "results/field-certificates.json.gz", "rt") as f:
            labels = dict(json.load(f)["receipts"])
        assert labels[example][predicted(data["bits"])] == ["hub"]
        assert all(
            r["selected"]["frequency_hz"] == 3 and r["omitted_same"] for r in data["stations"]
        )
        assert [r["index"] for r in data["stations"] if r["vote"] < 0] == [4]
        assert math.isclose(
            sum(r["vote"] for r in data["stations"]), float(row["points"]), abs_tol=1e-9
        )
        assert all(
            not any(
                r[t + "_" + f]
                for t in ("raw", "packet")
                for f in ("release", "convergence", "target_listed")
            )
            and not r["local_menu_near"]
            and r["selected_near"]
            and r["omission_agrees"]
            for r in record["station_checks"]
        )
