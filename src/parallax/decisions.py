"""Frozen empirical thresholds and display of the archive results."""

from __future__ import annotations

from .catalog import EPOCHS, SITES
from .front import coverage, predict
from .protocol import ALPHA, PRIMARY, Case, cases, families, normalized
from .study import load

EMPTY = -1.0e9


def statistic(row):
    return row["best_score"] if row["best_score"] is not None else EMPTY


def cutoff(values):
    values = sorted(values, reverse=True)
    k = int(ALPHA * (len(values) + 1))
    if k == 0:
        raise ValueError("insufficient controls")
    return values[k - 1]


def rank_p(values, x):
    return (1 + sum(v >= x for v in values)) / (1 + len(values))


def calibration(root, pin):
    records = [load(root, c, pin)["scores"] for c in cases("cal")]
    sync = {k: [r[k]["sync"] for r in records] for k in families()}
    word = {k: [statistic(r[k]) for r in records] for k in families()}
    envelope = [max(normalized(k, r[k]["sync"]) for k in families()) for r in records]
    max_word = [max(statistic(r[k]) for k in families()) for r in records]
    return {
        "receiver": pin,
        "alpha": ALPHA,
        "n": len(records),
        "sync": {k: cutoff(v) for k, v in sync.items()},
        "candidate": {k: cutoff(v) for k, v in word.items()},
        "max_sync": sorted(envelope),
        "max_candidate": sorted(max_word),
        "family_sync": cutoff(envelope),
        "family_candidate": cutoff(max_word),
    }


def decision(key, row, cut):
    return {
        "local_detection": bool(row["sync"] > cut["sync"][key]),
        "detection": bool(normalized(key, row["sync"]) > cut["family_sync"]),
        "matched": bool(statistic(row) > cut["candidate"][key]),
        "decode": bool(row["word"] and statistic(row) > cut["family_candidate"]),
    }


def members(key, order):
    group, method = key.split("/")
    epochs = list(EPOCHS) if group.startswith("both") else [EPOCHS[int(group[0])]]
    names = [s for s in order if not (group.endswith("-omit") and s == "lovell")]
    if method.startswith(("solo-", "average-")):
        names = [method.split("-")[1]]
    return [ep + "/" + s for ep in epochs for s in names]


def solo_conflicts(key, raw):
    """Conservative veto, including weaker converged or listed evidence."""
    g = key.split("/")[0]
    if g.startswith("both"):
        return []
    ref = raw[key]["word"]
    if not ref:
        return []
    veto = []
    for site in SITES:
        if site == "lovell" and g.endswith("-omit"):
            continue
        solo = raw[g[0] + "/solo-" + site]
        if solo["word"] or solo["converged"] or ref["bits"] in solo["listed"]:
            veto.append(site)
    return veto


def archive(root, pin, cut):
    record = load(root, Case("archive", 0), pin)
    raw = record["scores"]
    results = {}
    for k in families():
        row = raw[k]
        d = decision(k, row, cut)
        v = {
            a: row[a]
            for a in (
                "sync",
                "best_score",
                "gap",
                "attempts",
                "enumerated",
                "alternatives",
                "bp_pass",
            )
        }
        v.update(d)
        v["p_sync_family"] = rank_p(cut["max_sync"], normalized(k, row["sync"]))
        v["p_word_family"] = rank_p(cut["max_candidate"], statistic(row))
        v["converged_count"] = len(row["converged"])
        if d["decode"]:
            v.update(word=row["word"], method=row["method"], evidence=row["evidence"])
            v["solo_veto"] = solo_conflicts(k, raw)
            if len(row["contributions"]) == len(members(k, record["order"])):
                v["by_observation"] = {
                    name: {"log_evidence": score, "alignment_probability": post}
                    for name, score, post in zip(
                        members(k, record["order"]), row["contributions"], row["posterior"]
                    )
                }
        results[k] = v
    stations = {}
    for ep, rows in zip(EPOCHS, record["stations"]):
        for site, detail in zip(record["order"], rows):
            t, c = predict(ep, site)
            stations[ep + "/" + site] = {
                **detail,
                "nominal_onset_s": float(t),
                "nominal_doppler_hz": float(c[0]),
                "exposure": coverage(ep, site),
            }
    wins = [k for k in PRIMARY if results[k]["decode"] and not results[k]["solo_veto"]]
    return {
        "receiver": pin,
        "primary_network_only_candidates": wins,
        "rows": results,
        "stations": stations,
    }
