"""Rebuild all derived tables from the portable, label-free study results."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path

import numpy as np

from .splits import split_rows
from .stats import (
    DRAWS,
    LEVELS,
    ROOT,
    bootstrap,
    crossing,
    fit,
    fraction,
    interval,
    table,
    wilson,
)

SIZES = {
    "pair1": 1136,
    "pair2": 2144,
    "pair4": 4160,
    "pair8": 8192,
    "four1": 2144,
    "four2": 4160,
    "four4": 8192,
    "fixed": 4160,
    "mean": 8192,
}
NUMERIC = (
    "pilot",
    "score",
    "gap",
    "bp_searches",
    "list_trials",
    "crc_words",
    "proposed_exact",
    "matched",
    "detection",
    "accepted",
    "exact",
    "solo_veto",
    "bp_converged",
    "bp_exact",
)
SAMPLES = {"cal": 199, "off": 299, "uncoded": 32, "line": 32, "inject": 128}
GROUPS = ("0", "1", "both", "0-omit", "1-omit", "both-omit")


def load(path):
    return json.loads(path.read_bytes())


def dump(path, data):
    pending = path.with_suffix(".partial")
    pending.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")
    pending.replace(path)


def case_names():
    return [
        f"{kind}_{j:03d}" + ("" if value is None else f"_{value}")
        for kind, n in SAMPLES.items()
        for j in range(n)
        for value in (LEVELS if kind == "inject" else [None])
    ]


def read_ledger(root):
    methods = sorted(load(root / "calibration.json")["candidate"])
    ix = {k: i for i, k in enumerate(methods)}
    ci = {k: i for i, k in enumerate(case_names())}
    shape = (len(ci), len(ix))
    cells = {k: np.full(shape, np.nan) for k in NUMERIC}
    seen = np.zeros(shape, bool)
    with gzip.open(root / "trials.csv.gz", "rt", newline="") as f:
        for row in csv.DictReader(f):
            i, j = ci[row["case"]], ix[row["method"]]
            if seen[i, j]:
                raise ValueError("duplicate trial")
            seen[i, j] = True
            for k in NUMERIC:
                if row[k]:
                    cells[k][i, j] = float(row[k])
    if not seen.all() or any(not np.isfinite(v).all() for k, v in cells.items() if k != "gap"):
        raise ValueError("incomplete trial ledger")
    by_kind = {}
    first = 0
    for kind, n in SAMPLES.items():
        count = n * len(LEVELS) if kind == "inject" else n
        group = {k: v[first : first + count] for k, v in cells.items()}
        if kind == "inject":
            group = {k: v.reshape(n, len(LEVELS), len(methods)) for k, v in group.items()}
        by_kind[kind] = group
        first += count
    return methods, by_kind


def describe_controls(methods, study):
    records = []
    family = {}
    for kind in ("cal", "off", "uncoded", "line"):
        group = study[kind]
        n = len(group["score"])
        family[kind] = {}
        for k in ("detection", "accepted", "matched", "bp_converged", "crc_words"):
            family[kind][k] = fraction((group[k] > 0).any(axis=1).sum(), n)
        for j, key in enumerate(methods):
            row = {"group": kind, "method": key, "n": n}
            for label in ("detection", "accepted", "matched", "bp_converged", "crc_words"):
                hits = int(np.count_nonzero(group[label][:, j]))
                lo, hi = wilson(hits, n)
                row.update({label: hits, label + "_lo": lo, label + "_hi": hi})
            row["median_bp_calls"] = np.median(group["bp_searches"][:, j])
            row["median_list_assignments"] = np.median(group["list_trials"][:, j])
            records.append(row)
    return family, records


def station_rows(root):
    archive = load(root / "archive.json")
    cal = load(root / "calibration.json")
    for name, record in sorted(archive["stations"].items()):
        ep, site = name.split("/")
        method = ("0" if ep == "1151" else "1") + "/solo-" + site
        r = archive["rows"][method]
        h = record["hypotheses"][0]
        yield {
            "epoch": ep,
            "station": site,
            "nominal_s": record["nominal_onset_s"],
            "nominal_doppler_hz": record["nominal_doppler_hz"],
            "live_data": record["live_data"],
            "live_pilots": record["live_sync"],
            "lag_s": h["lag"],
            "residual_hz": h["hz"],
            "drift_hz_s": h["rate"],
            "solo_pilot": r["sync"],
            "individual_cut": cal["sync"][method],
            "individual_detection": int(r["local_detection"]),
            "family_pilot_p": r["p_sync_family"],
            "family_detection": int(r["detection"]),
            "verified_list_size": r["alternatives"],
            "best_log_score": r["best_score"],
            "lead": r["gap"],
            "family_word_p": r["p_word_family"],
            "solo_decode": int(r["decode"]),
        }


def rates(methods, study, draws):
    inj = study["inject"]
    exact = inj["exact"].astype(bool)
    proposed = inj["proposed_exact"].astype(bool)
    matched = proposed & inj["matched"].astype(bool)
    wrong = (inj["accepted"] > 0) & ~exact
    observed = {"matched": matched, "operational": exact}
    curves = []
    for block, ix in (
        ("all", slice(None)),
        ("nominal", slice(None, None, 2)),
        ("stress", slice(1, None, 2)),
    ):
        for j, key in enumerate(methods):
            for level_index, db in enumerate(LEVELS):
                n = len(exact[ix, level_index, j])
                row = {"method": key, "stratum": block, "snr_db": db, "n": n}
                for k, a in (
                    ("detected", inj["detection"]),
                    ("matched", matched),
                    ("exact", exact),
                    ("wrong", wrong),
                    ("bp_exact", inj["bp_exact"]),
                ):
                    hits = int(a[ix, level_index, j].sum())
                    lo, hi = wilson(hits, n)
                    row.update({k: hits, k + "_lo": lo, k + "_hi": hi})
                veto = inj["solo_veto"][ix, level_index, j]
                group, method = key.split("/")
                row["network_only"] = (
                    int((exact[ix, level_index, j] & (veto == 0)).sum())
                    if method in ("four4", "pair8") and not group.startswith("both")
                    else None
                )
                strict = row["network_only"]
                row["network_only_lo"], row["network_only_hi"] = (
                    wilson(strict, n) if strict is not None else (None, None)
                )
                curves.append(row)
    boot = bootstrap(study["cal"]["score"], inj["score"], proposed, inj["gap"], draws=draws)
    sensitivity, comparisons, paired = [], [], []
    for risk, outcome in observed.items():
        frac = outcome.mean(axis=0).T
        trend = fit(frac)
        cross = crossing(frac)
        boot_cross = crossing(boot[risk])
        for j, key in enumerate(methods):
            group, method = key.split("/")
            lo, hi, finite = interval(boot_cross[:, j])
            control = "matched" if risk == "matched" else "accepted"
            hits = int(study["off"][control][:, j].sum())
            lower, upper = wilson(hits, len(study["off"][control]))
            sensitivity.append(
                {
                    "method": key,
                    "gate": risk,
                    "bytes_per_radio_epoch": SIZES.get(method),
                    "false_alarms": hits,
                    "negative_cases": len(study["off"][control]),
                    "false_alarm_lo": lower,
                    "false_alarm_hi": upper,
                    "snr50_db": cross[j],
                    "snr50_lo": lo,
                    "snr50_hi": hi,
                    "finite_draws": finite,
                    "draws": draws,
                    "outside": "lower"
                    if trend[j, 0] > 0.5
                    else "higher"
                    if trend[j, -1] < 0.5
                    else "",
                }
            )
            references = [group + "/four4"]
            if group in ("0", "1"):
                # Also control byte budget for map-count comparisons and
                # hold the two-map input fixed for the mean-only ablation.
                secondary = {
                    "mean": ("pair8",),
                    "fixed": ("four2", "pair4"),
                    "pair4": ("four2",),
                    "pair2": ("four1",),
                }
                references.extend(
                    group + "/" + m
                    for m in secondary.get(method, ())
                    if group + "/" + m in methods
                )
            for ref in references:
                if ref == key:
                    continue
                r = methods.index(ref)
                diff = boot_cross[:, j] - boot_cross[:, r]
                lo, hi, n = interval(diff)
                comparisons.append(
                    {
                        "reference": ref,
                        "comparator": key,
                        "gate": risk,
                        "gain_db": cross[j] - cross[r],
                        "lo": lo,
                        "hi": hi,
                        "finite_draws": n,
                        "draws": draws,
                    }
                )
                for i, level in enumerate(LEVELS):
                    d = boot[risk][:, r, i] - boot[risk][:, j, i]
                    a, b, _ = interval(d)
                    paired.append(
                        {
                            "reference": ref,
                            "comparator": key,
                            "gate": risk,
                            "snr_db": level,
                            "hit_rate_difference": frac[r, i] - frac[j, i],
                            "lo": a,
                            "hi": b,
                            "ref_only": int((outcome[:, i, r] & ~outcome[:, i, j]).sum()),
                            "comparator_only": int(
                                (outcome[:, i, j] & ~outcome[:, i, r]).sum()
                            ),
                        }
                    )
    return curves, sensitivity, comparisons, paired


def main_study(root, draws=DRAWS):
    methods, study = read_ledger(root)
    family, controls = describe_controls(methods, study)
    points, senses, differences, paired = rates(methods, study, draws)
    table(root / "calibration-splits.csv", split_rows(methods, study, SIZES, draws))
    table(root / "stations.csv", station_rows(root))
    for name, data in [
        ("controls", controls),
        ("curves", points),
        ("sensitivity", senses),
        ("gain", differences),
        ("paired", paired),
    ]:
        table(root / (name + ".csv"), data)
    inj = study["inject"]
    wrong = (inj["accepted"] > 0) & (inj["exact"] == 0)
    summary = {
        "controls": family,
        "total_decisions": len(case_names()) * len(methods),
        "bootstrap_draws": draws,
        "independent_injection_groups": 128,
        "method_count": len(methods),
        "any_wrong_acceptance_across_levels_and_methods": fraction(
            wrong.any(axis=(1, 2)).sum(), len(wrong)
        ),
        "wrong_acceptances": int(wrong.sum()),
        "by_method": {},
    }
    for j, key in enumerate(methods):
        entry = {
            "exact_across_levels": int(inj["exact"][:, :, j].sum()),
            "detected_across_levels": int(inj["detection"][:, :, j].sum()),
            "wrong_across_levels": int(wrong[:, :, j].sum()),
        }
        group, method = key.split("/")
        if method in ("pair8", "four4") and not group.startswith("both"):
            strict = (inj["exact"][:, :, j] > 0) & (inj["solo_veto"][:, :, j] == 0)
            entry["strict_across_levels"] = int(strict.sum())
            entry["groups_with_at_least_one_strict"] = fraction(
                strict.any(axis=1).sum(), len(strict)
            )
        summary["by_method"][key] = entry
    dump(root / "summary.json", summary)


def field_study(root):
    groups = {}
    with (root / "field.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            groups.setdefault(r["kind"], []).append(r)
    rng = np.random.default_rng(19012027)
    pairs = rng.integers(0, 64, (DRAWS, 64))
    summary = {}
    for name, rows in groups.items():
        rows.sort(key=lambda r: int(r["pair"]))
        n = len(rows)

        def column(k):
            return np.array([int(r[k]) for r in rows])

        def tally(x):
            return fraction(x.sum(), n)

        values = {
            k: tally(column(k))
            for k in (
                "released",
                "incorrect",
                "exact",
                "strict_network_only",
                "first_exact",
                "local_exact",
                "guided_exact",
                "shared_exact",
                "lattice_exact",
            )
        }
        for k in ("first", "local", "guided", "shared", "lattice"):
            values[k + "_incorrect"] = tally(column(k + "_release") - column(k + "_exact"))
        values["any_raw_solo"] = tally(column("raw_solo") > 0)
        values["any_packet_solo"] = tally(column("packet_solo") > 0)
        values["any_exact_raw_solo"] = tally(column("raw_solo_exact") > 0)
        values["any_exact_packet_solo"] = tally(column("packet_solo_exact") > 0)
        values["conflict"] = tally(
            np.array([r["verdict"] == "conflicting messages" for r in rows])
        )
        values["all_omissions_confirm"] = tally(
            (column("exact") == 1) & (column("omit_same") == 7)
        )
        if rows[0]["first_near"] != "":
            values["all_first_peaks_off"] = tally(column("first_near") == 0)
            values["exact_all_first_peaks_off"] = tally(
                (column("first_near") == 0) & (column("exact") == 1)
            )
            values["strict_all_hints_off"] = tally(
                (column("hints_near") == 0) & (column("strict_network_only") == 1)
            )
            values["strict_all_menus_off"] = tally(
                (column("menu_near") == 0) & (column("strict_network_only") == 1)
            )
            for k in ("first", "local", "guided", "shared", "lattice"):
                delta = column("exact") - column(k + "_exact")
                lo, hi, _ = interval(delta[pairs].mean(axis=1))
                values["gain_over_" + k] = {
                    "difference": float(delta.mean()),
                    "lo": lo,
                    "hi": hi,
                }
        summary[name] = values
    dump(root / "field-summary.json", summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results")
    parser.add_argument("--part", choices=("study", "field", "both"), default="both")
    args = parser.parse_args()
    if args.part != "field":
        main_study(args.root)
    if args.part != "study":
        field_study(args.root)
    print("Wrote derived measures under", args.root)


if __name__ == "__main__":
    main()
