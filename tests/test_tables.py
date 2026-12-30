from __future__ import annotations

import numpy as np

from analysis.summarize import case_names, rates
from analysis.verify import methods


def test_every_operating_point_has_a_paired_reference():
    rng = np.random.default_rng(6111)
    names = sorted(methods())
    assert len(names) == 69 and len(set(case_names())) == 1714
    dims = (128, 9, len(names))
    level = np.linspace(-3, 3, 9)[None, :, None]
    signal = rng.standard_normal(dims) + level
    score = 73.0 + signal * 8.0
    truth = signal > -0.31
    blocked = rng.uniform(size=dims) < 0.2
    accepted = score >= 69
    simulated = {
        "cal": {"score": rng.uniform(55.0, 66.0, size=(199, len(names)))},
        "inject": {
            "score": score,
            "gap": np.full(dims, 22.0),
            "exact": truth & accepted,
            "proposed_exact": truth,
            "matched": score > 66.0,
            "accepted": accepted,
            "detection": signal > 0.32,
            "solo_veto": blocked,
            "bp_exact": signal > 1.0,
        },
        "off": {
            "matched": np.zeros((299, len(names))),
            "accepted": np.zeros((299, len(names))),
        },
    }
    curves, sens, comp, pairs = rates(names, simulated, draws=12)
    assert len(sens) == 138 and len(curves) == 69 * 9 * 3 and len(pairs) == len(comp) * 9
    assert all(r["finite_draws"] == 12 for r in sens)
    assert {("0/pair8", "0/mean"), ("1/four2", "1/fixed"), ("1/four4", "1/pair8")} <= {
        (x["reference"], x["comparator"]) for x in comp
    }
    for row in curves:
        if row["network_only"] is not None:
            assert row["network_only"] <= row["exact"] <= row["matched"]


def test_budget_view_keeps_measured_points_and_hides_other_strata(tmp_path, capsys):
    from analysis.explore import compare
    from analysis.stats import table

    table(
        tmp_path / "curves.csv",
        [
            dict(
                method="1/pair1",
                snr_db=-32,
                stratum="stress",
                exact=32,
                n=64,
                exact_lo=0.38,
                exact_hi=0.62,
            )
        ],
    )
    table(
        tmp_path / "sensitivity.csv",
        [
            dict(
                method="1/pair1",
                gate="operational",
                bytes_per_radio_epoch=1136,
                false_alarms=0,
                snr50_db=-33.51,
                snr50_lo=-34.0,
                snr50_hi=-33.0,
            )
        ],
    )
    compare(tmp_path, "1158", 1136, -32, "operational", False, "stress")
    out = capsys.readouterr().out
    assert "32/64" in out and "-33.51" not in out and "38.0%" in out
    compare(tmp_path, "1158", 1135, -32, "operational", False, "stress")
    assert "No tested packet" in capsys.readouterr().out


def test_same_risk_budget_view_preserves_sign_and_limit(capsys):
    from analysis.explore import compare
    from analysis.stats import ROOT

    compare(ROOT / "results", "1158", 4160, -32, "splits", False, "all")
    out = capsys.readouterr().out
    assert "4160" in out and "0.20   [0.11, 0.31]" in out and "2 × 8 bits" not in out
    compare(ROOT / "results", "1158", 8192, -32, "splits", True, "all")
    assert "0.01   [-0.05, 0.07]" in capsys.readouterr().out
