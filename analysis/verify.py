"""Audit the portable results using only the Python standard library.

This program implements the public decision rules separately. It does not
load the receiver, an IQ file or any candidate that was withheld.
"""

import argparse
import csv
import gzip
import hashlib
import json
import math
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITES = ("dwingeloo", "stockert", "wsrt", "darnhall", "markii", "pickmere", "lovell")
GROUPS = ("0", "1", "both", "0-omit", "1-omit", "both-omit")
LEVELS = (-36, -34, -33, -32, -31, -30, -29, -28, -26)
SIZES = {
    "fixed": 4160,
    "pair1": 1136,
    "pair2": 2144,
    "pair4": 4160,
    "pair8": 8192,
    "four1": 2144,
    "four2": 4160,
    "four4": 8192,
    "mean": 8192,
}
ABSENT = -1e9


def check(value, message):
    if not value:
        raise ValueError(message)


def identity(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(obj):
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    return hashlib.sha256(s.encode()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def sha(value):
    return len(value) == 64 and len(bytes.fromhex(value)) == 32


def source(which):
    d = load(ROOT / "protocol" / which)
    check(digest(d["inputs"]) == d["id"], "bad source manifest")
    for path, h in d["inputs"].items():
        if path == "inherited":
            parent = {
                "field.json": "freeze.json",
                "interference.json": "field.json",
                "diversity.json": "interference.json",
            }[which]
            check(h == load(ROOT / "protocol" / parent)["id"], "wrong parent")
            continue
        p = (ROOT / path).resolve()
        check(p.is_relative_to(ROOT) and identity(p) == h, "source mismatch in " + path)
    return d["id"]


def methods():
    names = set()
    for g in GROUPS:
        for m in ("fixed", "four4", "pair8", "power", "central", "geometry"):
            names.add(g + "/" + m)
        if g in ("0", "1"):
            for m in ("mean", "pair1", "pair2", "pair4", "four1", "four2"):
                names.add(g + "/" + m)
            names.update(g + "/solo-" + s for s in SITES)
        elif g == "both":
            names.update(g + "/average-" + s for s in SITES)
    return names


def normalize(k, score):
    group, method = k.split("/")
    times = 2 if group.startswith("both") else 1
    stations = 1 if method.startswith(("solo-", "average-")) else (6 if "-omit" in group else 7)
    n = times * stations
    return (score - 3 * n) / math.sqrt(n)


def rank(numbers, x):
    return (1 + sum(a >= x for a in numbers)) / (len(numbers) + 1)


def evidence_root(root, field=False):
    lock = load(ROOT / "protocol" / ("field.json" if field else "commitment.json"))
    label = "field-" if field else ""
    reveal = load(root / (label + "reveal.json"))
    expected = lock["seed_sha256" if field else "sha256"]
    check(
        sha(reveal["seed"])
        and hashlib.sha256(bytes.fromhex(reveal["seed"])).hexdigest() == expected,
        "wrong reveal",
    )
    id_key = "id" if field else "receiver"
    check(
        lock[id_key] == reveal[id_key] == source("field.json" if field else "freeze.json"),
        "unexpected receiver",
    )
    check(
        datetime.fromisoformat(reveal["sealed_utc"]) >= datetime.fromisoformat(lock["utc"]),
        "bad timeline",
    )
    seal = load(root / (label + "sealed.json"))
    check(
        digest(seal["records"]) == seal["root"] == reveal["root" if field else "record_root"],
        "bad record commitment",
    )
    check(
        len(seal["records"]) == reveal["records" if field else "record_count"], "record count"
    )
    check(
        all(sha(x) for x in seal["records"].values()) and seal["time"] == reveal["sealed_utc"],
        "record identity",
    )
    if field:
        check(identity(root / "field.csv") == reveal["csv"], "field table digest")
    return set(seal["records"])


def op(score, gap, global_cut):
    return score > global_cut and score >= 69 and (gap is None or gap >= 10)


def audit_archive(root):
    pin = source("freeze.json")
    stations = {t + "/" + s for t in ("1151", "1158") for s in SITES}
    files = load(ROOT / "protocol/streams.json")
    check(len({h for h in files.values() if sha(h)}) == len(files) == 26, "recording count")
    check(set(k.split("/")[-1].split("_")[0] for k in files) == set(SITES), "receiver scope")
    check(all(k.endswith(".sigmf-data") for k in files), "non-receiver input")
    archive = load(root / "archive.json")
    packets = load(root / "packets.json")
    cut = load(root / "calibration.json")
    check(
        packets["feeds"] == 26
        and pin == archive["receiver"] == packets["receiver"] == cut["receiver"],
        "mixed receivers",
    )
    check(
        stations == set(archive["stations"]) == set(packets["stations"]), "missing observation"
    )
    check(len(set(r["sha256"] for r in packets["stations"].values())) == 14, "packet duplicate")
    check(
        methods() == set(archive["rows"]) == set(cut["candidate"]) == set(cut["sync"]),
        "method mismatch",
    )
    for key, station in archive["stations"].items():
        wire = packets["stations"][key]
        check(wire["bytes"] == 8192 and sha(wire["sha256"]), "packet size or fingerprint")
        check(
            wire["data"] == station["live_data"] and wire["sync"] == station["live_sync"],
            "coverage",
        )
        check(
            len(station["hypotheses"]) == 4
            and 0 <= wire["data"] <= 63
            and 0 <= wire["sync"] <= 22,
            "hypothesis count",
        )
        for i, state in enumerate(station["hypotheses"]):
            check(
                abs(state["lag"]) <= 0.834
                and abs(state["hz"]) <= 2.25
                and abs(state["rate"]) <= 0.006697,
                "local grid",
            )
            if i == 0:
                check(
                    wire["first"]
                    == [
                        round(6 * state["lag"]),
                        round(state["hz"] / 0.1875),
                        round(state["rate"] * 56 / 0.1875),
                        state["width"],
                    ],
                    "wire header",
                )
    hits = []
    for key, r in archive["rows"].items():
        val = r["best_score"] if r["best_score"] is not None else ABSENT
        z = normalize(key, r["sync"])
        check(
            r["local_detection"] == (r["sync"] > cut["sync"][key]), "individual pilot decision"
        )
        check(r["detection"] == (z > cut["family_sync"]), "family pilot decision")
        check(r["matched"] == (val > cut["candidate"][key]), "candidate decision")
        check(r["decode"] == op(val, r["gap"], cut["family_candidate"]), "word decision")
        check(r["p_sync_family"] == rank(cut["max_sync"], z), "pilot rank")
        check(r["p_word_family"] == rank(cut["max_candidate"], val), "word rank")
        if r["decode"]:
            hits.append(key)
        else:
            check(
                not set(r).intersection({"proposed", "word", "listed", "converged", "bits"}),
                "rejected payload",
            )
    check(
        not hits and not archive["primary_network_only_candidates"],
        "reported miss inconsistent",
    )
    check(set(packets["groups"]) == {g + "/four4" for g in GROUPS}, "packet-only coverage")
    for key, r in packets["groups"].items():
        n = (2 if key.startswith("both") else 1) * (6 if "-omit/" in key else 7)
        check(r["packets"] == n and r["bytes"] == 8192 * n, "wire volume")
        check(
            math.isclose(r["score"], archive["rows"][key]["best_score"], abs_tol=0.001)
            and not r["accepted"],
            "packet replay",
        )
    print(
        "Verified the frozen source, 26 feeds, 14 packet receipts and all 69 archive decisions."
    )
    return cut


def crossing(rates):
    # Independent PAVA with explicit adjacent blocks of sum, length.
    blocks = []
    for value in rates:
        blocks.append([value, 1])
        while len(blocks) > 1:
            a, m = blocks[-2]
            b, n = blocks[-1]
            if a * n <= b * m:
                break
            blocks[-2:] = [[a + b, m + n]]
    y = [s / n for s, n in blocks for _ in range(n)]
    if y[0] > 0.5 or y[-1] < 0.5:
        return None
    for i, h in enumerate(y):
        if h == 0.5:
            return LEVELS[i]
        if h > 0.5:
            return LEVELS[i - 1] + (LEVELS[i] - LEVELS[i - 1]) * (0.5 - y[i - 1]) / (
                h - y[i - 1]
            )
    raise ValueError("unbracketed")


def audit_splits(root, blanks, correct):
    """Independent calculation via the distribution of the second order statistic.

    At descending rank r the calibration set has one higher and 197 lower
    entries. The r−2 remaining higher scores all fall in the test set.
    """
    denom = math.comb(498, 199)
    mass = [(r - 1) * math.comb(498 - r, 197) for r in range(2, 302)]
    check(sum(mass) == denom, "incomplete split distribution")
    check(
        sum(i * w for i, w in enumerate(mass)) * 100 == 299 * denom,
        "unmatched expected blank rate",
    )
    with (root / "calibration-splits.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    check(len(rows) == 69 and {r["method"] for r in rows} == methods(), "split table")
    points = {}

    def same(a, b):
        return not b if a is None else bool(b) and abs(a - float(b)) < 1e-7

    for row in rows:
        name = row["method"]
        pool = sorted(blanks[name], reverse=True)
        check(
            len(pool) == 498 and pool[300] > ABSENT and len(set(pool[:302])) == 302,
            "ambiguous blank rank",
        )
        check(
            row["bytes_per_radio_epoch"] == str(SIZES.get(name.split("/")[1], ""))
            and int(row["ordinary_blanks"]) == 498
            and int(row["calibration_pairs"]) == 199
            and int(row["signal_pairs"]) == 128
            and float(row["mean_blank_rate"]) == 0.01
            and 0 <= int(row["paired_draws"]) <= int(row["finite_draws"]) <= int(row["draws"])
            and int(row["draws"]) == 2000,
            "split design",
        )
        rates = []
        for db in LEVELS:
            scores = sorted(correct[name, db])
            # Count strictly larger true positives at each attainable cutoff.
            hits = sum(
                w * (len(scores) - bisect_right(scores, pool[j + 1]))
                for j, w in enumerate(mass)
            )
            rate = hits / (128 * denom)
            check(same(rate, row[f"hit_at_{db}"]), "averaged sensitivity curve")
            rates.append(rate)
        x = points[name] = crossing(rates)
        check(same(x, row["snr50_db"]), "averaged crossing")
    for row in rows:
        name = row["method"]
        ref = name.split("/")[0] + "/four4"
        a, b = points[name], points[ref]
        gain = None if a is None or b is None else a - b
        check(
            ref == row["reference"] and same(gain, row["gain_for_reference_db"]),
            "averaged difference",
        )
    print("Verified all 69 equal-rate curves by counting possible threshold ranks.")


def audit_study(root, cut):
    cases = evidence_root(root)
    expected = {
        f"{kind}_{i:03d}"
        for kind, n in (("cal", 199), ("off", 299), ("uncoded", 32), ("line", 32))
        for i in range(n)
    }
    expected.update(f"inject_{i:03d}_{db}" for db in LEVELS for i in range(128))
    check(cases == expected | {"archive_000"} and len(cases) == 1715, "incomplete study")
    names = methods()
    groups = {}
    word = defaultdict(list)
    pilot = defaultdict(list)
    blanks = defaultdict(list)
    correct = defaultdict(list)
    bounds = []
    maxima = []
    counts = Counter()
    any_hits = Counter()
    seen = set()
    with gzip.open(root / "trials.csv.gz", "rt", encoding="ascii", newline="") as f:
        for case, it in groupby(csv.DictReader(f), lambda r: r["case"]):
            rows = list(it)
            check(
                case not in seen
                and len(rows) == len(names)
                and {r["method"] for r in rows} == names,
                "duplicate or missing results",
            )
            seen.add(case)
            parts = case.split("_")
            kind = parts[0]
            inj = kind == "inject"
            db = int(parts[2]) if inj else 0
            band = int(rows[0]["band_hz"])
            key = ("line" if kind == "uncoded" else kind, int(parts[1]))
            check(
                groups.setdefault(key, band) == band
                and all(int(r["band_hz"]) == band for r in rows),
                "unpaired noise slices",
            )
            outcome = set()
            for r in rows:
                k = r["method"]
                hp, s = float(r["pilot"]), float(r["score"])
                gap = float(r["gap"]) if r["gap"] else None
                check(
                    math.isfinite(hp)
                    and math.isfinite(s)
                    and (gap is None or 0 <= gap < math.inf),
                    "nonfinite evidence",
                )
                check((int(r["crc_words"]) == 0) == (s == ABSENT), "empty list encoding")
                check((int(r["crc_words"]) < 2) == (gap is None), "runner up missing")
                z = normalize(k, hp)
                if kind == "cal":
                    word[k].append(s)
                    pilot[k].append(hp)
                exact = bool(int(r["proposed_exact"]))
                if kind in ("cal", "off"):
                    blanks[k].append(s)
                if inj and exact:
                    check(s > ABSENT, "empty positive proposal")
                    correct[k, db].append(s)
                matched = s > cut["candidate"][k]
                accepted = op(s, gap, cut["family_candidate"])
                detect = z > cut["family_sync"]
                check(inj or (not exact and not int(r["bp_exact"])), "control labelled as hit")
                check(
                    int(r["matched"]) == matched and int(r["detection"]) == detect,
                    "threshold error",
                )
                check(
                    int(r["accepted"]) == accepted and int(r["exact"]) == (accepted and exact),
                    "wrong gate",
                )
                check(bool(r["path"]) == accepted, "acceptance route")
                check(
                    int(r["bp_searches"]) <= 11 and int(r["list_trials"]) <= 7 * 13276,
                    "search budget",
                )
                for metric, value in {
                    "matched": matched and (not inj or exact),
                    "operational": accepted and (not inj or exact),
                    "accepted": accepted,
                    "detection": detect,
                    "wrong": accepted and not exact,
                }.items():
                    if value:
                        counts[k, kind, db, metric] += 1
                        outcome.add(metric)
            if kind == "cal":
                bounds.append(max(normalize(r["method"], float(r["pilot"])) for r in rows))
                maxima.append(max(float(r["score"]) for r in rows))
            for k in outcome:
                any_hits[kind, k] += 1
    check(
        seen == expected and len(set(groups.values())) == len(groups) == 658,
        "incomplete holdout",
    )
    freq = sorted(groups.values())
    check(min(b - a for a, b in zip(freq, freq[1:])) >= 204, "adjacent band overlap")
    check(
        all(
            abs(f - 1000) >= 3300
            and abs(f + 32500) >= 2800
            and min(abs(f - j) for j in (-7100, -5300, 6100, 7900)) >= 300
            for f in freq
        ),
        "holdout exclusion",
    )
    check(cut["n"] == 199 and cut["alpha"] == 0.01, "calibration design")
    check(
        sorted(bounds) == cut["max_sync"] and sorted(maxima) == cut["max_candidate"],
        "calibration maxima",
    )
    check(
        sorted(bounds)[-2] == cut["family_sync"]
        and sorted(maxima)[-2] == cut["family_candidate"],
        "family cut",
    )
    for method in names:
        check(
            sorted(word[method])[-2] == cut["candidate"][method]
            and sorted(pilot[method])[-2] == cut["sync"][method],
            "method cut",
        )
    summary = load(root / "summary.json")
    for kind, row in summary["controls"].items():
        for metric in ("detection", "accepted", "matched"):
            check(row[metric]["hits"] == any_hits[kind, metric], "control count")
    with (root / "sensitivity.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    check(
        len(rows) == 138
        and {(r["method"], r["gate"]) for r in rows}
        == {(k, g) for k in names for g in ("matched", "operational")},
        "sensitivity table",
    )
    for r in rows:
        k, gate = r["method"], r["gate"]
        check(
            int(r["draws"]) == 2000 and 0 <= int(r["finite_draws"]) <= 2000, "bootstrap count"
        )
        check(
            int(r["false_alarms"]) == counts[k, "off", 0, gate]
            and int(r["negative_cases"]) == 299,
            "false alarm count",
        )
        check(r["bytes_per_radio_epoch"] == str(SIZES.get(k.split("/")[1], "")), "cost")
        x = crossing([counts[k, "inject", db, gate] / 128 for db in LEVELS])
        check(
            (x is None and not r["snr50_db"])
            or (x is not None and abs(x - float(r["snr50_db"])) < 1e-6),
            "crossing",
        )
    print(
        "Verified 118,266 decisions, 658 paired slices, both rank cuts and 138 sensitivity estimates."
    )
    audit_splits(root, blanks, correct)
    return freq


def audit_field(root, main_freq):
    cases = evidence_root(root, field=True)
    summary = load(root / "field-summary.json")
    with (root / "field.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    negative = {"noise", "uncoded", "split", "unrelated"}
    kinds = negative | {"pilotless", "faint", "dual", "decoy", "wide", "independent", "outlier"}
    names = {f"{k}-{j:03d}" for k in kinds for j in range(144 if k == "noise" else 64)}
    check(len(rows) == 784 and {r["case"] for r in rows} == names == cases, "field coverage")
    sites = {}
    totals = Counter()
    for r in rows:
        kind, index = r["kind"], int(r["pair"])
        check(
            r["case"] == f"{kind}-{index:03d}"
            and int(r["bytes"]) == 7 * 8192
            and sha(r["packet_digest"]),
            "field identity",
        )
        check(sites.setdefault(index, int(r["band_hz"])) == int(r["band_hz"]), "field pairing")
        accepted = int(r["released"])
        exact = int(r["exact"])
        check(
            accepted == (r["verdict"] == "recovered")
            and accepted == exact + int(r["incorrect"]),
            "field verdict",
        )
        if accepted:
            check(
                float(r["points"]) >= 69 and (not r["margin"] or float(r["margin"]) >= 10),
                "field threshold",
            )
        if kind in negative:
            check(not exact, "negative control hit")
        veto = any(
            int(r[link + "_" + key])
            for link in ("raw", "packet")
            for key in ("solo", "converged", "listed")
        )
        check((exact and not veto) == int(r["strict_network_only"]), "field veto")
        check(
            0 < int(r["attempts"]) <= 401
            and 0 < int(r["raw_attempts"]) <= 224
            and 0 <= int(r["assignments"]) <= 402 * 13276
            and 0 <= int(r["raw_assignments"]) <= 224 * 13276,
            "field search budget",
        )
        for key in (
            "exact",
            "incorrect",
            "strict_network_only",
            "released",
            "first_exact",
            "local_exact",
            "guided_exact",
            "shared_exact",
            "lattice_exact",
        ):
            totals[kind, key] += int(r[key])
    freq = sorted(sites.values())
    check(
        len(freq) == 144 and min(b - a for a, b in zip(freq, freq[1:])) >= 204,
        "field slice spacing",
    )
    check(min(abs(x - y) for x in main_freq for y in freq) >= 200, "holdout independence")
    for (name, key), hits in totals.items():
        check(hits == summary[name][key]["hits"], "field total")
    print(
        "Verified 784 field decisions, vetoes, search limits and 144 additional disjoint slices."
    )


def audit_interference(root):
    """Recheck the post-failure decision rule without decoding software."""
    stamp = load(ROOT / "protocol/interference.json")
    reveal = load(root / "interference-reveal.json")
    sealed = load(root / "interference-sealed.json")
    check(
        stamp["id"] == source("interference.json") == reveal["id"], "wrong follow-up receiver"
    )
    check(
        datetime.fromisoformat(reveal["sealed_utc"]) >= datetime.fromisoformat(stamp["utc"])
        and reveal["sealed_utc"] == sealed["time"],
        "follow-up commitment order",
    )
    check(
        hashlib.sha256(bytes.fromhex(reveal["seed"])).hexdigest() == stamp["seed_sha256"],
        "test nonce",
    )
    check(
        sealed["root"] == reveal["root"] == digest(sealed["records"]), "follow-up record seal"
    )
    check(identity(root / "interference.csv") == reveal["csv"], "follow-up export")
    summary = load(root / "interference-summary.json")
    with (root / "interference.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    positive = {"clean", "mixed", "outage"}
    kinds = positive | {"fixed", "blank", "sweep", "flutter"}
    ids = {f"{k}-{j:03d}" for k in kinds for j in range(144 if k == "blank" else 96)}
    check(
        len(rows) == 2880 and set(sealed["records"]) == ids and reveal["records"] == 720,
        "follow-up coverage",
    )
    methods = {"maps", "phase", "filtered_maps", "filtered_phase"}
    index = {(r["case"], r["method"]): r for r in rows}
    check(set(index) == {(c, m) for c in ids for m in methods}, "follow-up branches")
    offsets = {}
    totals = Counter()
    for (case, label), r in index.items():
        j = int(r["pair"])
        kind = r["kind"]
        check(
            f"{kind}-{j:03d}" == case
            and int(r["bytes"]) == 7 * 8192
            and sha(r["transfer_receipt"]),
            "follow-up identity",
        )
        check(
            offsets.setdefault(j, int(r["band_hz"])) == int(r["band_hz"]),
            "follow-up slice reuse",
        )
        mode = label.split("_")[-1]
        altered = label.startswith("filtered")
        n = int(r["removed"])
        check(0 <= n <= 7 and (altered or not n), "carrier count")
        maximum = 401 if mode == "phase" else 4
        check(
            0 < int(r["calls"]) <= maximum
            and 0 <= int(r["assignments"]) <= (402 if mode == "phase" else 4) * 13276,
            "follow-up work bound",
        )
        before = int(r["initial"])
        after = int(r["released"])
        check(
            all(
                r[key] in {"0", "1"}
                for key in ("initial", "initial_exact", "released", "exact", "incorrect")
            ),
            "nonbinary follow-up outcome",
        )
        if before:
            check(
                0 <= int(r["support"]) <= 7 and math.isfinite(float(r["agreement"])),
                "invalid modulation statistic",
            )
            check(
                after == (float(r["agreement"]) >= 5 and int(r["support"]) >= 2),
                "tone-order veto",
            )
        else:
            check(
                not r["agreement"] and not r["support"] and not after, "promoted a noncandidate"
            )
        check(
            int(r["initial_exact"]) <= before
            and int(r["exact"]) == after * int(r["initial_exact"])
            and after == int(r["incorrect"]) + int(r["exact"]),
            "follow-up acceptance",
        )
        if kind not in positive:
            check(not int(r["initial_exact"]) and not r["word_receipt"], "negative control")
        elif before:
            check(sha(r["word_receipt"]), "missing receipt")
        if altered:
            raw = index[case, mode]
            check(n == int(index[case, "filtered_maps"]["removed"]), "different masks")
            if not n:
                check(
                    all(r[k] == raw[k] for k in r if k != "method"),
                    "identical input produced different outcomes",
                )
        for name, count, correct in [
            ("filter" if altered else "plain", before, int(r["initial_exact"])),
            ("both" if altered else "order", after, int(r["exact"])),
        ]:
            totals[kind, mode, name, "released"] += count
            totals[kind, mode, name, "exact"] += correct
            totals[kind, mode, name, "wrong"] += count - correct
    for (kind, mode, name, k), v in totals.items():
        cell = summary[kind][mode][name][k]
        n = 144 if kind == "blank" else 96
        check(
            v == cell["hits"] and cell["n"] == n and cell["rate"] == v / n,
            "incorrect follow-up summary",
        )
        if v == 0:
            check(
                abs(cell["one_sided_95_upper"] - (1 - 0.05 ** (1 / n))) < 1e-10,
                "incorrect zero-event bound",
            )
    for kind in kinds:
        cases = sorted(c for c in ids if c.startswith(kind + "-"))
        check(
            sum(int(index[c, "filtered_phase"]["removed"]) for c in cases)
            == summary[kind]["station_projections"],
            "wrong projection count",
        )
        if kind not in positive:
            continue
        for mode in ("phase", "maps"):
            base = {c for c in cases if index[c, mode]["initial_exact"] == "1"}
            protected = {c for c in cases if index[c, "filtered_" + mode]["exact"] == "1"}
            gain = summary[kind][mode]["paired_gain"]
            check(
                gain["new"] == len(protected - base)
                and gain["lost"] == len(base - protected)
                and gain["difference"] == (len(protected) - len(base)) / len(cases)
                and gain["draws"] == 2000
                and -1 <= gain["lo"] <= gain["hi"] <= 1,
                "paired follow-up comparison",
            )
    if (root / "field.csv").exists():
        with (root / "field.csv").open(newline="") as file:
            check(
                all(offsets[int(r["pair"])] == int(r["band_hz"]) for r in csv.DictReader(file)),
                "follow-up offsets",
            )
    print(
        "Verified 720 further tests, 2,880 wire and filter comparisons, and every order veto."
    )


def audit_diversity(root):
    """Recompute every public branch and veto without importing the receiver."""
    lock = load(ROOT / "protocol/diversity.json")
    reveal = load(root / "diversity-reveal.json")
    sealed = load(root / "diversity-sealed.json")
    check(source("diversity.json") == reveal["id"], "wrong diversity receiver")
    check(
        datetime.fromisoformat(reveal["sealed_utc"]) >= datetime.fromisoformat(lock["utc"])
        and reveal["sealed_utc"] == sealed["time"]
        and hashlib.sha256(bytes.fromhex(reveal["seed"])).hexdigest() == lock["seed_sha256"]
        and identity(root / "diversity.csv") == reveal["csv"]
        and sealed["root"] == reveal["root"] == digest(sealed["records"]),
        "diversity commitment",
    )
    expected = {
        "blank": 299,
        "flutter": 299,
        "clean": 64,
        "mixed": 64,
        "outage": 64,
        "twin": 32,
        "wander": 32,
        "dual": 32,
        "split": 32,
        "uncoded": 32,
    }
    positives = {"clean", "mixed", "outage", "dual"}
    names = {f"{k}-{j:03d}" for k, n in expected.items() for j in range(n)}
    labels = {"phase", "maps", "notched_phase", "notched_maps"}
    check(
        set(sealed["records"]) == names
        and len(names) == 950 == reveal["records"]
        and all(sha(s) for s in sealed["records"].values()),
        "incomplete diversity seal",
    )
    with (root / "diversity.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    summary = load(root / "diversity-summary.json")
    table = {(r["case"], r["method"]): r for r in rows}
    check(
        len(rows) == 3800 and set(table) == {(c, m) for c in names for m in labels},
        "incomplete diversity branches",
    )
    flags = (
        "raw_solo",
        "raw_converged",
        "raw_listed",
        "packet_solo",
        "packet_converged",
        "packet_listed",
    )
    binary = (
        *flags,
        "candidate",
        "candidate_exact",
        "released",
        "exact",
        "incorrect",
        "strict",
        "veto",
    )
    offsets = {}
    totals = Counter()
    for case in names:
        k, number = case.split("-")
        j = int(number)
        arms = {m: table[case, m] for m in labels}
        veto = any(int(row[field]) for row in arms.values() for field in flags)
        for m, r in arms.items():
            filtered = m.startswith("notched_")
            mode = m.split("_")[-1]
            ref = arms[mode]
            offset = int(r["band_hz"])
            check(
                r["kind"] == k
                and int(r["pair"]) == j
                and r["epoch"] == ("1151", "1158")[j % 2]
                and offsets.setdefault(j, offset) == offset
                and int(r["bytes"]) == 57344
                and sha(r["transfer_receipt"])
                and all(r[t] in ("0", "1") for t in binary),
                "diversity trial identity",
            )
            raw = j < 64
            check(
                int(r["raw_comparisons"]) == 7 * raw
                and int(r["veto"]) == veto
                and 0 <= int(r["coherent"]) <= 7
                and 0 <= int(r["notches"]) <= 14 * filtered
                and r["notches"] == arms[r["method"].replace(mode, "phase")]["notches"]
                and all(
                    r[f] == arms["phase"][f]
                    for f in (*flags[:3], "raw_calls", "raw_assignments", "coherent")
                ),
                "individual comparison mismatch",
            )
            if not raw:
                check(not any(int(r[x]) for x in flags[:3]), "unexpected raw solo")
            if filtered and int(r["notches"]) == 0:
                check(
                    all(r[t] == ref[t] for t in r if t != "method"), "identical input changed"
                )
            phase = mode == "phase"
            check(
                1 <= int(r["calls"]) <= (401 if phase else 4)
                and 0 <= int(r["assignments"]) <= (402 if phase else 4) * 13276
                and raw * 7 <= int(r["raw_calls"]) <= 602 * raw
                and 0 <= int(r["raw_assignments"]) <= 546 * 13276 * raw
                and (0 if phase else 7) <= int(r["map_solo_calls"]) <= (0 if phase else 28)
                and 0 <= int(r["map_solo_assignments"]) <= (0 if phase else 28 * 13276),
                "diversity search budget",
            )
            before, correct, after, exact = (
                int(r[t]) for t in ("candidate", "candidate_exact", "released", "exact")
            )
            if before:
                z = float(r["agreement"])
                support = int(r["support"])
                radius = int(r["radius"])
                check(
                    math.isfinite(z)
                    and 0 <= support <= 7
                    and -1 <= radius < 64
                    and (z >= 5 and support >= 2) == bool(after) == (radius >= 3),
                    "diversity gate",
                )
            else:
                check(
                    not after and not any(r[t] for t in ("agreement", "support", "radius")),
                    "new word after refusal",
                )
            check(
                correct <= before
                and exact == correct * after
                and int(r["incorrect"]) == after - exact
                and int(r["strict"]) == (exact and raw and not veto),
                "diversity label or strict veto",
            )
            if k in positives:
                check(sha(r["word_receipt"]) if before else not r["word_receipt"], "word proof")
            else:
                check(
                    not correct
                    and not r["word_receipt"]
                    and not int(r["packet_listed"])
                    and not int(r["raw_listed"]),
                    "negative trial label",
                )
            for variant, release, hit in [
                ("notch" if filtered else "parent", before, correct),
                ("both" if filtered else "veto", after, exact),
            ]:
                for key, value in (
                    ("released", release),
                    ("exact", hit),
                    ("wrong", release - hit),
                    ("strict", hit and not veto and raw),
                ):
                    totals[k, mode, variant, key] += int(value)
            if filtered:
                change = exact - int(ref["candidate_exact"])
                totals[k, mode, "new"] += int(change == 1)
                totals[k, mode, "lost"] += int(change == -1)
        totals[k, "either"] += int(
            any(int(arms[m]["released"]) for m in ("notched_phase", "notched_maps"))
        )
        totals[k, "notches"] += int(arms["notched_phase"]["notches"])
    check(
        len(set(offsets.values())) == 299
        and all(
            f in range(-97000, -14500, 384) or f in range(44000, 95000, 384)
            for f in offsets.values()
        ),
        "diversity band separation",
    )

    def rate(cell, hits, n):
        check(
            cell["n"] == n and cell["hits"] == hits and cell["rate"] == hits / n,
            "diversity rate",
        )
        if hits == 0:
            check(
                abs(cell["one_sided_95_upper"] - (1 - 0.05 ** (1 / n))) < 1e-10,
                "zero event bound",
            )

    for k, n in expected.items():
        data = summary[k]
        rate(data["either"], totals[k, "either"], n)
        check(data["notches"] == totals[k, "notches"], "notch accounting")
        for mode in ("phase", "maps"):
            for variant in ("parent", "notch", "veto", "both"):
                for key in ("released", "exact", "wrong", "strict"):
                    rate(data[mode][variant][key], totals[k, mode, variant, key], n)
            if k in positives:
                p = data[mode]["paired_gain"]
                check(
                    p["new"] == totals[k, mode, "new"]
                    and p["lost"] == totals[k, mode, "lost"]
                    and p["difference"] == (p["new"] - p["lost"]) / n
                    and p["draws"] == 2000
                    and -1 <= p["lo"] <= p["hi"] <= 1,
                    "diversity paired comparison",
                )
    print(
        "Verified 950 pre-echo tests, 3,800 branch records and all frequency and solo vetoes."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results")
    parser.add_argument("--archive-only", action="store_true")
    args = parser.parse_args()
    cut = audit_archive(args.root)
    if not args.archive_only:
        main_freq = audit_study(args.root, cut)
        audit_field(args.root, main_freq)
        audit_interference(args.root)
        audit_diversity(args.root)


if __name__ == "__main__":
    main()
