"""Methods, fixed observation results, field model and source notes."""

from analysis.figures import BLUE, INK, SLATE, observations

from .layout import L, R


def cover(b, primary, field):
    b.page("Earth–Venus–Earth   /   17 October 2026")
    b.txt(L, 96, "A radio array in 8 KiB per telescope", 24.2, "Bold", limit=520)
    b.txt(
        L,
        126,
        "Distributed Q65-120B reception from asynchronous recordings",
        14,
        "Regular",
        SLATE,
        limit=520,
    )
    b.txt(L, 155, "Parallax-Q65 contributors", 10.8, "Bold")
    b.txt(R, 155, "Technical report   /   December 2026", 9.1, "Regular", SLATE, "end")
    b.y = 186
    b.p(
        "Could seven receivers recover one message bounced off Venus when none could read it alone? We found no accepted word in the 11:51 or 11:58 UTC recordings. The repeat and six-station analyses also missed. No pilot detection crossed the full-search threshold.",
        11,
        16.9,
        12,
    )
    b.p(
        "The first receiver sends four possible alignments, each as a compact table of evidence for every possible tone. A second design sends a low-bit complex waveform. The hub can then search beyond every local peak and test whether independent radios agree on an unknown sequence of tones.",
        10.6,
        15.7,
        12,
    )
    b.line(L, b.y - 4, R, b.y - 4)
    b.y += 20
    for x, value, label in [
        (L, "7", "Telescopes"),
        (L + 132, "26", "Recorded feeds"),
        (L + 264, "8,192", "Bytes per radio"),
        (L + 400, "0 / 69", "Archive decodes"),
    ]:
        b.txt(x, b.y, value, 16.5, "Bold", INK)
        b.txt(x, b.y + 16, label, 8.7, "Regular", SLATE)
    b.y += 30
    b.line(L, b.y - 4, R, b.y - 4)
    b.y += 18
    b.heading("What the controlled tests establish")
    if primary and field:
        u = field["pilotless"]["strict_network_only"]
        v = field["faint"]["strict_network_only"]
        b.p(
            "In the 11:58 noise at −32 dB per station, the four-map receiver recovered all 128 hidden words. In 127 cases every solo failed the strict test. At the same nominal candidate risk, four maps reduced the estimated signal needed for 50% recovery by 0.16 dB compared with two maps at the same byte budget.",
            10.0,
            14.4,
            9,
        )
        b.p(
            f"With the pilots erased, the second receiver achieved {u['hits']}/64 strictly network-only recoveries at −30 dB, the planned endpoint. At −32 dB the count was {v['hits']}/64 (95% interval {v['low']:.1%} to {v['high']:.1%}). The stronger signal helped more receivers decode alone.",
            10.0,
            14.4,
            9,
        )
        b.p(
            "The first receiver released no word on 299 blanks and false words on all 32 constant carriers. In a separate time window the final waveform receiver withheld all 299 phase-modulated carriers. With a −32 dB message added it recovered 64/64, including 29 strictly network-only. No later method revisited Venus.",
            10.0,
            14.4,
            10,
        )
    else:
        b.gap(131)
    b.heading("Limits of the result")
    b.p(
        "Detection, decoding and exact recovery have separate criteria. The blinded tests add simulated signals to recorded noise. The tests cannot establish a successful reception from Venus."
    )
    b.note(
        "The source, local commitments, observer credits, reproducible controls and per-radio evidence are available with the software. This is a technical report on a public experiment. The results have not undergone external peer review."
    )
    b.txt(L, 719, "github.com/nazeeh111/Parallax-Q65", 10, "Bold", BLUE)
    b.file.linkURL(
        "https://github.com/nazeeh111/Parallax-Q65", (L, 61, R, 86), relative=0, thickness=0
    )


def scope(b):
    b.page("01    /    Background", "Where the synchronization problem starts")
    b.p(
        "An early timing or frequency error moves the integration window away from a weak tone. The receiver may then discard a useful recording before the other telescopes see it. We ask what information should cross a constrained link while that choice is still uncertain."
    )
    b.heading("What prior work suggests")
    b.p(
        "Quasar uses terrestrial transmissions to synchronize ground stations for weak satellite signals [1]. Wimmer et al. use correlations between receiver branches to track phase and frequency blindly [16]. In our simulation, independent complex fades can make the mean cross-correlation zero even for the same tones. We preserve phase within a radio and compare tone powers across radios."
    )
    b.p(
        "Noels and colleagues derive iterative synchronization using soft estimates of the transmitted data [2]. Yue and colleagues use code-assisted estimation of offsets in satellite reception [3]. These ideas motivate using the rest of the array to revisit a station’s synchronization. We separate that proposal step from evidence accounting."
    )
    b.p(
        "Recent work by Mahin Zaeem and colleagues considers distributed reception under fronthaul constraints, exchanging quantized soft symbols over multiple stages [4]. Here a station sends one packet, with no subsequent queries. Ordered-statistics decoding [5] motivates a search over reliable symbol positions. We adapt it to the punctured Q65 code."
    )
    b.heading("What we can test")
    b.p(
        "The main comparison fixes one payload, a 120 s slot and a budget of 8,192 application bytes per telescope. A network-only result requires a valid decode from one epoch and the failure of every participating solo search. Repeats and omission of Lovell are separate tests. No finite comparison proves that all possible single-radio receivers would fail."
    )
    b.p(
        "Q65-120B has 85 symbol intervals lasting 4/3 s each. The 22 known pilot slots use a single carrier. Each remaining slot selects one of 64 tones spaced by 1.5 Hz [6, 7]. The 77 unknown payload bits are padded to 78 and grouped into 13 six-bit symbols. Two more symbols carry a 12-bit cyclic redundancy check, or CRC. The encoder punctures both, leaving 63 transmitted data symbols."
    )
    b.heading("Limits on what the receiver knows")
    b.p(
        "The allowed physical information consists of the protocol, signal band, observing schedule, receiver clock and an orbit model. No transmitted audio, predicted text, station identity, callsign database, known payload bits or word from an earlier epoch enters a decoder. Only the randomized tests can address blindness to message content."
    )
    b.note(
        "The contribution tested here is an engineering combination of acquisition, compact evidence and auditing. We make no priority claim for quantized reception, code-aided synchronization or pilot-free acquisition."
    )


def geometry(b):
    b.page("02    /    Recordings", "From 26 SigMF files to 14 observations")
    b.p(
        "We used the 17 October 2026 receiver archives [8, 9]. Dwingeloo supplied one feed. Each of six other sites supplied two. Effelsberg was excluded throughout. Each file has 401 seconds of complex signed 16-bit samples at 250,000 samples/s. The input totals 10,426,000,000 bytes, excluding headers."
    )
    b.heading("A physical prediction for each path")
    b.p(
        "The transmit-file reference times are 11:51:22 and 11:58:23 UTC. We account for one second of lead-in and a 1,000 Hz base tone following the CAMRAS receiver procedure [10]. We model Dwingeloo to Venus and Venus to the moving receiver separately, iterating light time with the JPL DE421 ephemeris [15]. The round trip takes about 280.5 s. The recording starts about one second before the transmit file, so the expected first pilot is about 282.5 s into each capture."
    )
    b.p(
        "For each leg, define v1 and v2 as velocities projected along the ray at emission and reception. With c the speed of light, the ratio below accounts for the time dependence of the endpoints. We multiply the two ratios before shifting the radio frequency."
    )
    b.formula("Leg frequency ratio   =   (c − v2) / (c − v1)")
    b.p(
        "The spherical approximation subtracts 6,051.8 km per leg. A cubic fit gives the frequency offset in receiver time at a 1,299.650 MHz reference. This predicts the nominal center of the return. Surface scattering, site clocks and oscillator errors leave residual shifts."
    )
    b.heading("The local signal path")
    b.p(
        "We retain format, center frequency, timestamps and outage intervals from SigMF [11]. An overlap-save Fourier filter extracts 120 s starting 3 s before predicted onset. We remove the integrated frequency sweep, sample at 192 complex values/s and put the sync carrier at −48 Hz. Each dwell spans 256 samples."
    )
    b.p(
        "The station blanks gaps on either feed with an extra 125 ms guard, then erases any intersecting dwell. It estimates noise robustly, limits impulses and whitens dual feeds using their covariance. A two-by-two pilot covariance estimates polarization. When its evidence is weak we retain weight on both feeds."
    )
    b.p(
        "We send one observation per site and epoch. A fingerprint on each feed blocks accidental duplicate submissions, including a single feed repeated inside a dual-feed packet. The evaluator shuffles anonymous observations together across the two epochs. It sends the omission index separately and restores station names only after scoring."
    )
    b.note(
        "In particular, two polarizations never count as two telescopes. The phase of one station is never added directly to that of another. Nearby stations and common interference can still produce statistically dependent observations."
    )


def likelihoods(b):
    b.page("03    /    Frozen receiver", "A packet carries competing explanations")
    b.p(
        "A radio examines 11 start lags within ±5/6 s, 25 midpoint frequency shifts within ±2.25 Hz, three drift choices and two line profiles. The 1,650 pilot scores use only known pilot positions for positive signal evidence. The sync frequency during interior data dwells helps penalize continuous interference. A physical prior favors smaller corrections."
    )
    b.p(
        "For one alignment, the radio scores all 64 tones in each of 63 data slots. The original two-map packet uses one byte per score. The primary four-map packet uses four bits per score. Both spend 8,064 bytes on the maps and 128 bytes on alignment, quantizer, coverage, fingerprint and checksum fields. Square-root companding allocates finer steps to low powers."
    )
    b.heading("Proposal generation")
    b.p(
        "The hub first tries the best pilot choice and an average of the log likelihoods. It then removes one observation at a time. A short pass of the nonbinary code on the other observations estimates the tone distribution. Its agreement with each candidate alignment changes the proposal weights for the held-out station. Two more trials use the updated soft and hard choices."
    )
    b.p(
        "The QRA decoder runs without a priori message bits [7]. A separate ordered search picks 15 reliable, linearly independent received rows over the 64-element field. It solves for all 15 information and check symbols while trying at most three substitutions among the top four choices per row. The budget is 13,276 assignments per basis, with up to 48 passing candidates retained."
    )
    b.p(
        "A candidate must satisfy the pad bit and the polynomial CRC. The separate matrix encoder and the upstream C accumulator must agree on the coded word. These tests establish consistency. A long search through noise routinely finds valid codewords."
    )
    b.heading("One contribution per observation")
    b.p(
        "Normalize each row by its mean likelihood across tones. Let L(i,h,b) be the sum of their log ratios along the re-encoded word b at radio i and alignment h. Let w(i,h) be the original pilot probability. The ranking score in natural-log units is"
    )
    b.formula("S(b)  =  sum over i of log [ sum over h of w(i,h) exp L(i,h,b) ].")
    b.p(
        "All slots of one word share one alignment within each term. We average likelihoods across alternatives, then add log evidence across observations. The reweighted proposal maps never vote again. Each distinct word appears once in the final list."
    )
    b.note(
        "The code is linear over symbols, with a separate bit-level CRC constraint. The source includes ordinary nonbinary sum-product decoding and the bounded reliability-ordered search. Neither requires a dictionary of valid messages."
    )


def design(b, cut):
    b.page("04    /    Validation", "A detection, a decode and a correct word")
    b.p(
        "We froze the code, input hashes, search budgets and acceptance rules before processing the echo band. Calibration uses 199 offset-frequency pairs. For each pair we run every estimator on the same observations and record the maxima over the 69 searches. Strict exceedance of the second-highest calibration value has nominal rank risk 2/200 under exchangeability."
    )
    b.heading("Two operational decisions")
    b.p(
        f"A pilot statistic measures the best synchronization evidence. The protocol subtracts three units per observation and divides by the square root of their count. The maximum across the search family sets a common threshold of {cut['family_sync']:.2f}. A pilot hit says nothing by itself about the message bits."
    )
    b.p(
        f"The best verified candidate must exceed the family word threshold of {cut['family_candidate']:.2f}, reach at least 69 natural-log units and beat every distinct searched alternative by at least 10. With only one word, the last condition is vacuous. A solo accepted at the score and margin floors, any converged valid solo, or even a solo list containing the network word vetoes a network-only claim."
    )
    b.heading("What each frequency pair contributes")
    b.table(
        ["Use", "Pairs", "Scored cases", "What changes"],
        [
            ["Calibration", "199", "199", "Derive cuts before the echo search"],
            ["Held-out noise", "299", "299", "No signal inserted"],
            ["Stress controls", "32", "64", "An uncoded transmission or a line"],
            ["Hidden signals", "128", "1,152", "One word at nine strengths"],
            ["On-band archive", "1", "1", "Two received epochs"],
        ],
        [119, 52, 86, 263],
        step=21,
        size=8.9,
        left=(0, 3),
    )
    b.p(
        "Each of the 658 off-band pairs preserves both times and seven sites. The spacing is at least 204 Hz. We exclude the echo neighbourhood, receiver zero and all four development bands. The 32 stress pairs are deliberately reused within that control comparison."
    )
    b.p(
        "Before scoring we locally committed to a random 32-byte test seed by SHA-256. A separate worker receives measurements without the seed, names or labels. We sealed all 1,715 case records before revealing the seed and checking exact equality of all 77 bits. A public reference would only be consulted after an accepted archive decode."
    )
    b.note(
        "The local commitments make changes auditable. They do not provide an external timestamp or third-party custody. The two pilot and word endpoints have separate maximum tests. Per-estimator pilot flags and matched sensitivity thresholds are diagnostics."
    )


def archive(b, a, root):
    b.page("05    /    Observed sky", "No accepted Venus message")
    b.p(
        "No estimator passed either family gate. That includes both individual epochs, both repeat combinations, all tuned solo searches, the per-radio averages and the raw centralized receiver. No answer was needed for grading this miss."
    )
    b.fig(
        observations(root),
        "Figure 1. The strips show expected slot positions and coverage. A pilot p value compares the solo statistic with the maximum from each calibration pair. Bold values passed the individual pilot test only.",
    )
    b.heading("Strongest verified word score in each search")
    rows = []
    for g, name in zip(
        ("0", "1", "both", "0-omit", "1-omit", "both-omit"),
        (
            "11:51",
            "11:58",
            "Repeats",
            "11:51 without Lovell",
            "11:58 without Lovell",
            "Repeats without Lovell",
        ),
    ):
        vals = [
            a["rows"][g + "/" + k]["best_score"]
            for k in ("four4", "pair8", "fixed", "power", "geometry", "central")
        ]
        rows.append([name] + ["—" if v is None else f"{v:.1f}".replace("-", "−") for v in vals])
    b.table(
        ["Group", "4 × 4", "2 × 8", "Fixed", "Power", "Nominal", "Central"],
        rows,
        [150, 57, 57, 53, 59, 71, 73],
        step=18.8,
        size=8.35,
    )
    b.note(
        "4 × 4 denotes four maps at four bits. 2 × 8 uses two maps at eight bits. A dash marks an empty verified list. Scores differ across models. All are below the operational floor of 69."
    )
    b.p(
        "Lovell crossed its individual pilot threshold twice. The two adjusted p values were 0.030 and 0.040, and the two-epoch Lovell statistic reached 0.020. The central pilot passed only its individual test at 11:58 and across repeats. These values did not meet the 0.010 family threshold."
    )
    b.p(
        "At 11:51 each e-MERLIN radio retained just 28 data and 9 pilot intervals. At 11:58 all radios had full coverage. Gaps alone therefore cannot explain both misses."
    )
