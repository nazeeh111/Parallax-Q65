"""Typeset quantitative findings directly from the two trial ledgers."""

from __future__ import annotations

import csv
from pathlib import Path

from analysis.figures import SITES, sensitivity


def fmt(x, n=2):
    return f"{float(x):.{n}f}".replace("-", "−") if x not in ("", None) else "—"


def compact(p):
    return f"{p['hits']}/{p['n']} ({p['low']:.1%} to {p['high']:.1%})"


def records(path):
    with Path(path).open(newline="") as f:
        return list(csv.DictReader(f))


def outcomes(b, root, primary):
    b.page("06    /    Hidden injections", "What changed when a signal was present")
    b.p(
        "We injected 128 independent uniform 77-bit words into measured noise. Each word and channel draw was held fixed across nine levels and shared across methods. The reference encoder generated continuous-phase tones. Each site received independent complex fading, random polarization and up to 1 dB of power variation. The standard deviation of the narrow component ranged from 0.08 to 0.40 Hz, with a weaker broad component."
    )
    b.p(
        "Half the trials had larger receiver clock and frequency errors. We preserved the actual gaps and applied the full synchronization search. Signal-to-noise ratio is given per station in dB relative to noise in 2,500 Hz, summing polarization ratios when both were present."
    )
    rows = records(root / "curves.csv")
    by = {(r["method"], int(r["snr_db"])): r for r in rows if r["stratum"] == "all"}
    body = []
    for level in (-36, -34, -33, -32, -31, -30, -29, -28, -26):
        row = [fmt(level, 0)]
        for group in ("0", "1"):
            r = by[group + "/four4", level]
            row.extend([r["detected"], r["exact"], r["network_only"]])
        body.append(row + [by["both/four4", level]["exact"]])
    b.heading("Number of successes per 128 trials with four 4-bit maps")
    b.table(
        ["dB", "51 pilot", "51 exact", "51 only", "58 pilot", "58 exact", "58 only", "Repeat"],
        body,
        [41, 68, 71, 65, 68, 71, 65, 71],
        size=8.55,
        step=18.2,
    )
    b.note(
        "51 and 58 denote the 11:51 and 11:58 noise observations. Pilot means detection at the family cut. Exact requires operational acceptance and all 77 correct bits. Only excludes every solo veto. Repeat tests both epochs jointly. Different columns measure different endpoints."
    )
    b.heading("Full-search controls")
    groups = primary["controls"]
    off = groups["off"]
    b.p(
        f"Among 299 noise pairs held out from calibration, {off['crc_words']['hits']} produced at least one checksum-valid proposal. The pilot family triggered on {off['detection']['hits']} (2.34%, 95% interval 1.14% to 4.75%). The operational word family released {off['accepted']['hits']}. The two-sided 95% Wilson interval for the release rate is {off['accepted']['low']:.2%} to {off['accepted']['high']:.2%}."
    )
    phrase = (
        "The one-sided 95% upper bound for zero releases in 299 trials is 1.00% under a binomial model. "
        if not off["accepted"]["hits"]
        else ""
    )
    b.p(
        phrase
        + f"The search accepted a word on {groups['uncoded']['accepted']['hits']}/32 pilot-plus-uncoded controls and {groups['line']['accepted']['hits']}/32 continuous lines. Across all methods and levels, {primary['wrong_acceptances']} accepted injection decisions had the wrong bits."
    )
    b.note(
        "Confidence intervals condition on exchangeable frequency slices. Shared hardware and interference can correlate them. No interval here measures the probability of a genuine echo at another epoch."
    )


def bandwidth(b, root):
    b.page("07    /    Transfer cost", "Sensitivity at matched nominal risk")
    b.p(
        "Each estimator has its own candidate threshold from the same 199 calibration pairs. A hit here means the highest scoring proposed word exceeds that threshold and matches all bits. This diagnostic allows weaker candidates than operational acceptance. The measured false-alarm counts on fresh controls can differ even at the same nominal setting."
    )
    b.fig(
        sensitivity(root),
        "Figure 2. Each point shows the estimated 50% recovery level on one epoch. Raw central processing pools local pilot surfaces and revisits complex samples. Its input is much larger than a map packet. It is a reference with a different search budget.",
    )
    rows = [r for r in records(root / "sensitivity.csv") if r["gate"] == "matched"]
    index = {r["method"]: r for r in rows}
    table = []
    for k, name in (
        ("pair1", "Two 1-bit maps"),
        ("four2", "Four 2-bit maps"),
        ("fixed", "Fixed alignment"),
        ("pair8", "Two 8-bit maps"),
        ("four4", "Four 4-bit maps"),
        ("central", "Centralized IQ"),
    ):
        row = [name]
        for j in ("0", "1"):
            r = index[j + "/" + k]
            if r["finite_draws"] != "2000":
                raise ValueError("report incomplete crossings in the table note")
            row.extend(
                [
                    fmt(r["snr50_db"]),
                    f"[{fmt(r['snr50_lo'])}, {fmt(r['snr50_hi'])}]",
                    r["false_alarms"],
                ]
            )
        table.append(row)
    b.table(
        ["Receiver", "51 dB", "95% interval", "51 FA", "58 dB", "95% interval", "58 FA"],
        table,
        [115, 51, 106, 45, 51, 106, 46],
        step=18.5,
        size=8.5,
        strong=(5,),
    )
    b.note(
        "FA counts exceedances among 299 blank pairs. All 2,000 bootstrap samples crossed 50% in the displayed rows. Station bytes include all metadata. The downloadable table covers both gates."
    )
    b.p(
        "We fit a nondecreasing curve by least squares and interpolate the first 50% crossing in dB. We resampled whole injection pairs and calibration pairs together across methods 2,000 times. Intervals use the 2.5th and 97.5th percentiles of finite crossings only. We never extrapolate.",
        9.6,
        14,
        8,
    )


def comparisons(b, root, summary):
    b.page("08    /    Baselines", "How much did combining help?")
    b.p(
        "Every solo searches up to six measured modes plus the nominal alignment, with up to eleven 40-iteration decoder calls. The repeat benchmark averages two power maps at each site. Fixed alignment sends one map. The geometry benchmark uses the predicted track. Power stacking combines normalized spectral powers before decoding."
    )
    vals = summary["by_method"]
    senses = {
        r["method"]: r for r in records(root / "sensitivity.csv") if r["gate"] == "operational"
    }
    rows = []
    for key, title in [("solo-" + k, n) for k, n in SITES.items()] + [
        ("power", "Power stack"),
        ("geometry", "Nominal track"),
        ("fixed", "Fixed alignment"),
        ("central", "Centralized IQ"),
        ("pair8", "Two 8-bit maps"),
        ("four4", "Four 4-bit maps"),
        ("omit", "Four maps, no Lovell"),
    ]:
        row = [title]
        for g in ("0", "1", "both"):
            method = g + "/" + key if key != "omit" else g + "-omit/four4"
            if g == "both":
                method = method.replace("solo-", "average-")
            r = senses[method]
            row.extend([vals[method]["exact_across_levels"], fmt(r["snr50_db"])])
        rows.append(row)
    b.table(
        ["Receiver", "51 hits", "51 dB", "58 hits", "58 dB", "Repeat", "Both dB"],
        rows,
        [142, 64, 61, 64, 61, 64, 64],
        step=17.7,
        size=8.25,
        strong=(13,),
    )
    b.note(
        "Hits are exact operational decodes summed over 1,152 attempts per column. The dB columns report the estimated level for half recovery. A dash means the measured curve did not bracket half recovery. The same 128 messages recur at each level."
    )
    b.heading("Paired differences at the matched candidate cut")
    lookup = {
        (r["reference"], r["comparator"]): r
        for r in records(root / "gain.csv")
        if r["gate"] == "matched"
    }
    table = []
    for a, z, label in [
        ("four4", "pair8", "Four vs. two at 8 KiB"),
        ("four4", "pair4", "8,192 vs. 4,160 bytes"),
        ("four2", "fixed", "Four vs. one at 4,160 B"),
        ("pair8", "mean", "Feedback vs. mean"),
        ("four4", "central", "Four vs. centralized IQ"),
    ]:
        row = [label]
        for g in ("0/", "1/"):
            r = lookup[g + a, g + z]
            row.append(
                fmt(r["gain_db"]) + "  [" + fmt(r["lo"]) + ", " + fmt(r["hi"]) + "]"
                if r["gain_db"]
                else "—"
            )
        table.append(row)
    b.table(
        ["Comparison", "11:51 gain in dB", "11:58 gain in dB"],
        table,
        [182, 169, 169],
        size=8.7,
        step=19,
    )
    b.note(
        "Positive values favor the first method. Brackets give paired 95% bootstrap intervals. The bytes row holds precision at four bits and varies the number of maps. These comparisons have different search costs and no multiplicity adjustment."
    )


def splits(b, root):
    b.page("09    /    Calibration check", "What if we had split the blanks differently?")
    b.p(
        "A nominal 1% rate leaves room for unequal observed false alarms. In this additional analysis we keep the recorded scores and the original calibration rule. We average over every assignment of the 498 ordinary blank pairs to 199 calibration and 299 validation pairs. These are alternative analyses of the same observations. They cannot change a receiver decision."
    )
    b.heading("An exactly matched average")
    b.p(
        "Compare each blank to 199 others. A blank passes if it is among the top two of the 200. Every such group has two distinct winners for each receiver. Each member takes a turn as the test case. The average validation rate is therefore exactly 2/200 for every receiver. Across splits, the central 95% range of counts is 0 to 10 in 299. A single split produces zero with probability 15.9%."
    )
    b.p(
        "For a correct leading proposal on an injection, let k count blanks with at least its score. A calibration set can contain at most one of these k for the proposal to pass. Write C(n,r) for the number of ways to choose r out of n. The fraction of splits that pass is"
    )
    b.formula("P(pass)   =   [C(498 − k, 199) + k × C(498 − k, 198)] / C(498, 199).")
    b.p(
        "An absent or incorrect proposal earns zero. Average this credit over 128 injected pairs at each level before fitting the half-recovery point. A second implementation checks the result by counting the possible ranks of the second-highest calibration score."
    )
    s = {r["method"]: r for r in records(root / "calibration-splits.csv")}
    b.heading("Signal needed for half recovery and gain from four 4-bit maps")
    rows = []
    for g, desc in (("0", "11:51"), ("1", "11:58"), ("1-omit", "11:58, no Lovell")):
        for method, label in [
            ("pair8", "Two 8-bit"),
            ("pair4", "Two 4-bit"),
            ("fixed", "Fixed"),
        ]:
            key = g + "/" + method
            if key not in s:
                continue
            r = s[key]
            if r["paired_draws"] != "2000":
                raise ValueError("check finite split counts")
            rows.append(
                [
                    desc,
                    label,
                    f"{int(r['bytes_per_radio_epoch']):,}",
                    fmt(r["snr50_db"]),
                    fmt(s[g + "/four4"]["snr50_db"]),
                    f"{fmt(r['gain_for_reference_db'])}  [{fmt(r['gain_lo'])}, {fmt(r['gain_hi'])}]",
                ]
            )
    b.table(
        ["UTC", "Packet A", "Bytes", "A (dB)", "4 maps (dB)", "Gain, 95% interval"],
        rows,
        [99, 86, 51, 60, 65, 159],
        step=18,
        size=8.35,
        left=(0, 1),
    )
    b.p(
        "At the same 8 KiB budget the four-map gain persists with all stations. At 11:58 without Lovell the interval includes zero. This comparison uses candidate scores only. The exact average follows from the ranks and cannot certify the risk of a deployed system.",
        9.6,
        14,
        9,
    )
    b.note(
        "Bytes include metadata for packet A. Four 4-bit maps cost 8,192 bytes. Intervals use 2,000 paired resamples of whole blank and signal pairs. Each resample repeats the averaging calculation. Stress controls remain separate."
    )


def field_results(b, field):
    b.page("12    /    Second experiment", "Can a radio array work without pilots?")
    b.p(
        "The field test used 144 new frequency slices from the 11:58 recordings. We ran seven-radio noise controls on all 144, then reused the first 64 slices across ten additional scenarios. The evaluator held back new random words. A separate worker performed the full-precision solo tests. The hub received only seven fixed-size packets per event."
    )
    b.heading("Exactly correct messages out of 64 in each scenario")
    rows = []
    for k, name, db in [
        ("pilotless", "Pilot outage, one feed", "−30"),
        ("faint", "Same draws, fainter", "−32"),
        ("dual", "Outage, all feeds", "−29"),
        ("decoy", "False pilot trains", "−30"),
        ("wide", "Three 24 s gaps", "−30"),
        ("independent", "Independent clocks", "−29"),
        ("outlier", "One contrary word", "−29"),
    ]:
        r = field[k]
        rows.append(
            [
                name,
                db,
                *[
                    r[x]["hits"]
                    for x in (
                        "any_exact_raw_solo",
                        "first_exact",
                        "local_exact",
                        "lattice_exact",
                        "exact",
                        "strict_network_only",
                    )
                ],
            ]
        )
    b.table(
        ["Scene", "dB", "Solo", "First", "Menu", "Data", "Hub", "Only"],
        rows,
        [174, 40, 47, 48, 54, 49, 49, 59],
        size=8.5,
        step=20,
        strong=(1,),
    )
    b.note(
        "Solo counts trials where at least one full-precision radio recovered the target. First fixes each station’s best pilot. Menu keeps local alternatives. Data tests the unknown-tone search alone. Hub uses every proposal and the conflict gates. Only removes any raw or packet solo success, convergence or target list entry."
    )
    p = field["pilotless"]
    weak = field["faint"]
    b.p(
        f"The predeclared endpoint at −30 dB was {compact(p['strict_network_only'])} under the strict network-only rule. At −32 dB it was {compact(weak['strict_network_only'])}. No radio recovered the weaker signal alone. For {weak['strict_all_menus_off']['hits']} of those trials, no local menu was within 1/3 s and 0.6 Hz of the injected alignment."
    )
    b.p(
        "The data-only search failed when clocks varied independently. The local menus then succeeded on all 64 words. With missing pilots at −30 dB, all 64 pairs favor the hub over local menus. Resampling cannot measure the uncertainty of that unanimous difference."
    )
    b.heading("Controls with no unique common message")
    rows = []
    for k, title in [
        ("noise", "Recorded noise"),
        ("split", "Four vs. three valid words"),
        ("uncoded", "Pilots with uncoded tones"),
        ("unrelated", "Seven unrelated words"),
    ]:
        row = field[k]["released"]
        rows.append([title, row["n"], row["hits"], f"{row['low']:.2%} to {row['high']:.2%}"])
    b.table(
        ["Scene", "Trials", "Releases", "95% interval"],
        rows,
        [207, 69, 86, 158],
        step=18.5,
        size=8.4,
    )
    wrong = sum(
        field[k]["incorrect"]["hits"]
        for k in ("pilotless", "faint", "dual", "decoy", "wide", "independent", "outlier")
    )
    b.note(
        f"Any release in these four controls is counted as a failure. The positive scenarios had {wrong} wrong releases in total. These are separate engineering tests. They do not add evidence to the Venus decision or use the main study’s matched-risk thresholds."
    )
