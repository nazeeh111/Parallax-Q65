"""The frequency bound, time-disjoint challenge and its separate outcomes."""

from analysis.diagnosis import SIGNALS, diagnose
from analysis.figures import deletion


def principle(b, sample):
    b.page("15    /    Frequency diversity", "Could three frequencies explain the word?")
    b.p(
        "A carrier with wandering phase can spread power over several tones. Earlier work uses erasures during decoding [17]. Here we apply a budgeted worst-case test [18] after decoding. The word must retain evidence even if each radio loses the measurements at its own most helpful frequencies."
    )
    b.heading("A worst case we can compute exactly")
    b.p(
        "Allow up to q deleted frequencies per station. For one radio and tone k, take its measured score at every slot where the word uses k. Subtract the mean score for k over all 63 data slots from each reading. Their sum c(k) measures that frequency’s contribution above the random permutation average."
    )
    b.formula("Worst excess   =   sum of c(k)   −   sum of the largest q positive c(k).")
    b.p(
        "Erasing a frequency zeroes the corresponding columns of the order matrix. This removes the observed score and its permutation expectation together. The losses therefore add. Sorting the positive contributions gives the exact worst loss over every subset of at most q frequencies. Choices at different radios are independent, so the worst array excess is the sum of their individual worst excesses."
    )
    b.p(
        "Keep the original permutation scales fixed. Require the same array threshold of 5 and at least two individual values of 1.5 after removing up to three tones at each site. Three allows one line plus adjacent bins. The bound also covers any three nonadjacent tones."
    )
    b.fig(
        deletion(sample),
        "Figure 4. The simulated pilotless example passes through 14 removals per station. This is a property of the order check on a fixed word and fixed tracks. It does not predict whether a new search would decode the altered signal.",
    )
    b.note(
        "If all time variation were confined to three tone columns per radio, deleting those columns would leave zero excess. Such a case cannot pass. The same limitation applies to a real message with very little frequency variation. Broadband interference and search selection remain possible sources of error."
    )


def design(b):
    b.page("16    /    Last experiment", "Testing in a different part of the recording")
    b.p(
        "An order check can withhold a false word. It cannot restore a true word that never reached the candidate list. We added a station operation to recover useful signal even when a carrier changes phase too quickly for the first subtraction method."
    )
    b.heading("A moving notch at each station")
    b.p(
        "After fitting one coherent chirp, examine normalized power in intact one-second blocks. Rank 16,337 frequency and drift tracks by mean power capped at five per block. A station must have at least 24 intact blocks. Only the highest ranked track can trigger a notch, and it must reach 1.65 noise units in at least 62% of the blocks."
    )
    b.p(
        "Follow the estimated drift, zero frequencies within 0.65 Hz of the track and taper the filter back to unity at 1.05 Hz. Process continuous spans separately and never bridge a gap. Allow at most two notches. Neither the time slots nor the payload guide the filter. A real signal overlapping that band also loses power."
    )
    b.heading("Separating the test from earlier development")
    b.p(
        "The previous tests used the echo arrival window. We now use seconds 125 to 245 of the recordings. The windows share neither samples nor filter context. A check of overall sample amplitudes preceded selection of the time interval. We excluded the initial high-amplitude transmission interval and the echo band."
    )
    b.p(
        "We selected 299 baseband offsets spaced by at least 384 Hz across both epochs. Each slice uses seven simultaneous stations. The primary comparison uses one feed per site. A separate trial uses all available feeds. The stations and the observing day remain the same."
    )
    b.heading("A frozen test of 950 cases")
    b.p(
        "Blank and flutter cases use all 299 slices. The first 64 also carry three paired conditions. Each uses a fresh random word at −32 dB per station. Clean has all pilots. Mixed adds the fluttering line to clean. Outage removes only the injected pilots from mixed. Another five conditions use the first 32 slices. Each condition retains the full acquisition and decoding search."
    )
    b.p(
        "Each station sends a single 8 KiB packet to an isolated hub. Runs with and without notches, and with different encodings, never vote together. The strict designation excludes success, verified convergence or any listing of the target by individual radio searches on original samples, cleaned samples or any of the packet alternatives."
    )
    b.note(
        "We recorded the receiver and randomization commitment before scoring. Each job produced a sealed record. Grading followed completion of the entire set. The source lock and exact waveform models are recorded in protocol/diversity.md and the accompanying manifest."
    )


def results(b, values):
    b.page("17    /    Independent sample windows", "What the earlier receiver noise showed")
    b.p(
        "Parent applies a coherent fit and the original order check. Veto adds the frequency deletion check alone. Notch adds the moving filter alone. Both applies the two additions in sequence. Each comparison holds the packet size fixed."
    )
    b.heading("Exact recoveries and strict network-only results")
    rows = []
    for key, label in (
        ("clean", "Clean"),
        ("mixed", "Mixed"),
        ("outage", "Outage"),
        ("dual", "Dual, two lines"),
    ):
        for wire, title in (("phase", "Waveform"), ("maps", "Four maps")):
            d = values[key][wire]
            hit = d["both"]["exact"]
            rows.append(
                [
                    label,
                    title,
                    hit["n"],
                    *[d[x]["exact"]["hits"] for x in ("parent", "veto", "notch", "both")],
                    d["both"]["strict"]["hits"],
                    d["both"]["wrong"]["hits"],
                ]
            )
    b.table(
        ["Condition", "Packet", "N", "Parent", "Veto", "Notch", "Both", "Only", "Wrong"],
        rows,
        [102, 80, 36, 54, 48, 49, 47, 51, 53],
        step=17,
        size=8.3,
        left=(0, 1),
    )
    m = values["mixed"]["phase"]
    g = m["paired_gain"]
    r = m["both"]["strict"]
    b.p(
        f"Only and Wrong refer to Both. For mixed waveform cases the change in exact recovery was {100 * g['difference']:+.1f} percentage points (95% paired interval {100 * g['lo']:+.1f} to {100 * g['hi']:+.1f}). We gained {g['new']} and lost {g['lost']} correct words. The strict result was {r['hits']}/{r['n']} (95% interval {r['low']:.1%} to {r['high']:.1%}).",
        9.5,
        13.8,
        9,
    )
    b.heading("False releases with no unique common message")
    rows = []
    for key, label in (
        ("blank", "Blank"),
        ("flutter", "Phase modulation"),
        ("twin", "Two moving lines"),
        ("wander", "Irregular drift"),
        ("split", "Competing words"),
        ("uncoded", "Uncoded tones"),
    ):
        r = values[key]
        cells = [
            r[wire][v]["released"]["hits"]
            for wire in ("phase", "maps")
            for v in ("parent", "both")
        ]
        rate = r["phase"]["both"]["released"]
        rows.append(
            [
                label,
                rate["n"],
                *cells,
                r["either"]["hits"],
                f"{rate['low']:.1%} to {rate['high']:.1%}",
            ]
        )
    b.table(
        ["Condition", "N", "W first", "W both", "M first", "M both", "Either", "95% W both"],
        rows,
        [118, 35, 48, 52, 48, 52, 49, 118],
        step=17.3,
        size=8.15,
        left=(0,),
    )
    b.note(
        "W and M denote waveform and four-map packets. First is the parent. Either counts a trial once if either final version released any word. Rate intervals are Wilson intervals. Paired differences use 2,000 bootstrap resamples of whole slices. The tables include all conditions, with other intervals in the released data."
    )
    b.p(
        "There were zero final waveform releases in 299 unmodified blanks and zero in 299 phase-modulated carrier controls. The one-sided 95% upper bound is 0.997% per condition under a binomial model. The two groups share slices. The 32-trial controls have a much weaker zero-event bound of 8.94%.",
        9.5,
        13.8,
        9,
    )
    b.p(
        "Four-map packets failed the split-array test in 13/32 cases (95% interval 25.5% to 57.7%). Only the waveform path checks for competing subgroups. Use it when there could be different messages at the sites.",
        9.5,
        13.8,
        9,
    )


def interpretation(b, root):
    b.page("18    /    Interpretation", "Why 64 correct words count as 29")
    b.p(
        "In the mixed trials, the waveform hub returned the exact target on every one of 64 attempts. That alone does not answer the original question. Could any participating station have supplied a solution on its own?"
    )
    b.heading("How each exact hit was classified")
    b.p(
        "The strict rule gives priority to caution. If a solo list contained the target anywhere, we excluded that recovery. If no list contained it, we still excluded a recovery whenever a solo accepted any word or converged on a verified word. This last exclusion can be triggered by interference."
    )
    data = diagnose(root)
    rows = []
    for kind in SIGNALS:
        counts = data[kind, "both"]
        rows.append(
            [
                kind.capitalize(),
                *[counts[k] for k in ("trials", "exact", "listed", "other", "strict")],
            ]
        )
    b.table(
        ["Signal", "Trials", "Exact", "Target listed", "Other veto", "Strict"],
        rows,
        [106, 66, 66, 109, 101, 72],
        step=21,
        size=8.9,
    )
    b.note(
        "The final three columns partition the exact waveform recoveries. The breakdown into two reasons for exclusion is descriptive and was computed after grading. The strict rule itself was fixed in advance. Reproduce the calculation with python3 analysis/diagnosis.py."
    )
    b.p(
        "When pilots were absent, the target appeared in no individual list in any of the 62 exact recoveries. The strict rule still withheld credit on 32 of them, leaving 30/64 network-only successes (95% interval 35.2% to 58.9%). With the two-feed condition and a stronger signal, all 32 words were correct but none qualified as network-only."
    )
    b.heading("Which safeguard did what?")
    b.p(
        "The moving filter restored the missing waveform recoveries. The deletion check alone rescued none, as expected from a veto. It removed all 15 false waveform releases on the 299 phase-modulated carrier controls even without the moving filter. With the filter already applied, the veto made no additional difference in those controls."
    )
    b.p(
        "The filter also applied 319 notches across the 299 blank arrays. It responds to persistent power without knowing its origin. All 64 clean waveform cases still decoded, but loss on weaker signals or on bands overlapping a real carrier remains possible."
    )
    b.heading("A limitation of the last trial design")
    b.p(
        "Mixed trials produced 3/32 strict successes in the 11:51 group and 26/32 in the 11:58 group. An even or odd index determined both the recording epoch and whether the interfering frequency was near sync or spread across the data band. These effects are confounded. A future study should independently randomize carrier placement within each recording epoch."
    )
