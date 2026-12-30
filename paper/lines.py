"""Post-failure study. The target observation is never rescored."""

from __future__ import annotations


def diagnosis(b, audit):
    b.page("13    /    Failure analysis", "Why a constant carrier passed the code")
    main = audit["main"]
    b.p(
        f"All 32 continuous-tone controls fooled at least one search. Both primary single-epoch receivers failed on all 32. Among 2,208 correlated decisions on these controls, {main['line_releases']:,} released words. All {main['line_releases_with_one_data_tone']:,} used only one distinct data tone on re-encoding. These were false releases even though they satisfied the CRC, padding, reconstruction and evidence tests."
    )
    b.p(
        "A linear code admits a constant data pattern. A carrier shift or leakage can make a narrow signal resemble that pattern. Under an independent uniform-tone reference, the same line can therefore provide positive evidence in almost every dwell. Replacing the code, or raising a threshold calibrated on ordinary blanks, would leave the mismatch with persistent interference unresolved."
    )
    b.heading("First safeguard    Fit a persistent carrier locally")
    b.p(
        "A radio fits one line with constant frequency slope. It searches within ±61 Hz across 25 slopes, then refines one peak. Only coherent power above a fixed floor can trigger subtraction. At least 70% of intact one-second blocks must project strongly enough along a common feed direction. This helps protect intermittent synchronization symbols. The radio subtracts one fitted waveform per feed before compression."
    )
    b.heading("Second safeguard    Check the order of the tones")
    b.p(
        "Let the reconstructed data tone at slot j be y(j). At the selected alignment, put the measured score at time t for tone y(j) in entry A(t,j). Clip the scores and sum the matrices across stations. Remove row and column means from A, adding back the grand mean, to form D. The observed order follows the diagonal."
    )
    b.formula("Order contrast   =   trace(D) / sqrt[ sum of squared entries of D / 62 ].")
    b.p(
        "Under a uniform permutation, the expected sum is zero. The diagonal terms of its second moment contribute the sum of squares divided by 63. For two distinct rows, sampling different columns without replacement adds the sum of squares divided by 63 × 62 after summing over row pairs. This gives the stated variance even with repeated columns."
    )
    b.p(
        "Identical tone labels give identical columns and zero contrast by convention. Require a combined contrast of at least 5, with at least two radios above or equal to 1.5. This veto never increases the original score. It can reject a valid, nearly constant data sequence too."
    )
    b.note(
        "The word and alignment were selected using these data. The contrast has no normal-theory significance interpretation. We froze both safeguards together and tested the entire search on new receiver bands. The archive decision stayed fixed."
    )


def performance(b, values):
    b.page("14    /    Interference trial", "What survives the two safeguards?")
    b.p(
        "At 11:51 we set aside 144 additional frequency slices at the offsets used for the 11:58 field trials. We preserved the original gaps. The first 96 slices received six additional conditions in matched groups. We sealed 720 cases before opening the answers. Each hub invocation received exactly seven packets of 8,192 bytes."
    )
    b.p(
        "The mixed trial adds a coherent sweeping carrier to precisely the same word, fading and noise as the clean trial. Half the sweeps have midpoint frequencies near sync. The rest are spread across the data band. The outage case removes injected pilots, uses one feed and adds the same kind of interference. The flutter control adds periodic phase modulation outside the fitted model."
    )
    b.heading("Positive trials    Exact recoveries of 96 words")

    def matrix(pairs, metric):
        result = []
        for key, title in pairs:
            for m, label in (("phase", "Waveform"), ("maps", "Four maps")):
                r = values[key][m]
                x = r["both"][metric]
                result.append(
                    [
                        title,
                        label,
                        *[
                            r[variant][metric]["hits"]
                            for variant in ("plain", "order", "filter", "both")
                        ],
                        f"{x['low']:.1%} to {x['high']:.1%}",
                    ]
                )
        b.table(
            ["Condition", "Packet", "Original", "Order", "Subtract", "Both", "95% for both"],
            result,
            [101, 84, 57, 51, 60, 43, 124],
            step=18.5,
            size=8.55,
            left=(0, 1),
        )

    matrix(
        [("clean", "Clean −30 dB"), ("mixed", "Mixed −30 dB"), ("outage", "Outage −29.5")],
        "exact",
    )
    b.heading("Negative trials    Any word released")
    matrix(
        [
            ("blank", "Blank, 144"),
            ("fixed", "Fixed, 96"),
            ("sweep", "Sweep, 96"),
            ("flutter", "Flutter, 96"),
        ],
        "released",
    )
    p = values["mixed"]["phase"]["paired_gain"]
    a = values["mixed"]["phase"]["both"]
    b.p(
        f"The primary mixed-signal comparison gained {p['new']} and lost {p['lost']} waveform recoveries versus the original. The paired change was {100 * p['difference']:+.1f} percentage points (95% bootstrap interval {100 * p['lo']:+.1f} to {100 * p['hi']:+.1f}). The protected waveform receiver made {a['wrong']['hits']} wrong releases on these 96 mixed inputs.",
        9.6,
        13.7,
        9,
    )
    b.note(
        "Order applies the veto. Subtract fits one chirp. Both applies the fit before the veto. Rate intervals use Wilson bounds. The waveform receiver released four false words on flutter, and the map receiver released two. These failures overlap in one case. We used all five cases for engineering and excluded them from the next test."
    )
