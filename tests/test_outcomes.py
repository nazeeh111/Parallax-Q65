"""Independent checks of paired contrasts, vetoes and union false releases."""

from __future__ import annotations

import csv

import pytest

from analysis.diagnosis import diagnose
from analysis.diversity_audit import summarize
from analysis.verify import ROOT, audit_interference, check, identity, load


def test_paired_misses_and_competing_methods_are_not_double_counted():
    records = {}
    for i in range(4):
        for mode in ("phase", "maps"):
            for filtered in (False, True):
                # A different word can be released, rejected or correctly withheld.
                k = ("notched_" if filtered else "") + mode
                hit = i in (1, 2, 3) if filtered else i == 0
                blocked = i == 3 or (i == 1 and mode == "maps")
                label = f"mixed-{i:03d}"
                records[label, k] = {
                    "kind": "mixed",
                    "candidate": 1,
                    "candidate_exact": int(hit),
                    "released": int(not blocked),
                    "exact": int(hit and not blocked),
                    "veto": int(i == 1),
                    "notches": int(filtered),
                }
    group = summarize(records)["mixed"]
    p = group["phase"]
    assert p["parent"]["exact"]["hits"] == 1 and p["parent"]["wrong"]["hits"] == 3
    assert p["both"]["exact"]["hits"] == 2 and p["both"]["strict"]["hits"] == 1
    assert p["paired_gain"]["lost"] == 1 and p["paired_gain"]["new"] == 2
    assert p["paired_gain"]["difference"] == 0.25
    assert group["maps"]["paired_gain"]["difference"] == 0
    assert group["either"]["hits"] == 3
    assert group["notches"] == 4


def test_released_line_summary_and_study_receipt():
    root = ROOT / "results"
    audit_interference(root)
    data = load(root / "interference-summary.json")
    # Two affected packet formats can belong to a single noisy event.
    with (root / "interference.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    ids = []
    for mode in ("phase", "maps"):
        affected = {
            r["case"]
            for r in rows
            if r["kind"] == "flutter"
            and r["method"] == "filtered_" + mode
            and r["released"] == "1"
        }
        assert len(affected) == data["flutter"][mode]["both"]["released"]["hits"]
        ids.append(affected)
    assert len(ids[0] | ids[1]) == 5
    assert len(ids[0] & ids[1]) == 1


def test_read_only_provenance_checks_catch_changed_file(tmp_path):
    from analysis.collect import copy_verified

    before = tmp_path / "source"
    after = tmp_path / "destination"
    before.write_bytes(b"number 1")
    copy_verified(before, after)
    copy_verified(before, after)
    assert identity(before) == identity(after)
    after.write_bytes(b"number 2")
    with pytest.raises(ValueError, match="refusing"):
        copy_verified(before, after)
    check(after.read_bytes() == b"number 2", "changed destination was overwritten")


def test_post_seal_exclusions_partition_the_exact_hits():
    data = diagnose(ROOT / "results")
    for kind, values in {
        "clean": (64, 1, 7, 56),
        "mixed": (64, 1, 34, 29),
        "outage": (62, 0, 32, 30),
        "dual": (32, 30, 2, 0),
    }.items():
        combined = data[kind, "both"]
        assert combined == data[kind, "1151"] + data[kind, "1158"]
        assert tuple(combined[k] for k in ("exact", "listed", "other", "strict")) == values
    assert data["mixed", "1151"]["strict"] == 3
    assert data["mixed", "1158"]["strict"] == 26
