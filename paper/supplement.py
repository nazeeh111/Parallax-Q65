"""Data-only acquisition, replay and literature."""

from analysis.figures import demo


def lattice(b, sample):
    b.page("10    /    Second receiver", "When every pilot peak is wrong")
    b.p(
        "A radio that sends only its strongest alignments can discard the right one. In a separate experiment, each station keeps a narrow complex waveform at 132 samples/s. Four bits per sampling instant take 7,920 bytes. A 272-byte header adds six pilot hints, a time mask, duplicate checks, an event digest and a checksum."
    )
    b.p(
        "A single projected channel has two bits for each quadrature. With uncertain polarization the radio keeps the signs of both components on both feeds. We use a two-bit projection only for a strong polarized pilot with compatible energy in data slots. Quantization trades sensitivity for a chance to revisit the alignment [12]."
    )
    b.heading("Look for the same unknown tone")
    b.p(
        "At one trial time, carrier and drift, let u be a radio’s table of scaled data powers. Define F(u) by taking the mean of exp(u) over the 64 tones, then its log, then summing over data slots. The alignment proposal maximizes"
    )
    b.formula("Agreement  =  F(sum of radio tables) − sum of F(each table).")
    b.p(
        "The first term fits one shared but unknown tone per slot. The second fits independent choices. If only one radio favors a tone and every other radio is flat, the two terms cancel. For identical tones the radios reinforce one another. The search uses no particular coded message."
    )
    b.p(
        "A whole-tone frequency shift relabels almost the entire 64-tone alphabet without moving much spectral energy. We search 12,125 cells for the fractional offset, time and drift. For each of two distinct peak families, we try every in-band shift by an integer multiple of 1.5 Hz. The code and checksum can reject the wrong labels. Eight interleaved sums cover the carrier grid without recomputing all 64 tones at every shift."
    )
    b.heading("How a word can be refused")
    b.p(
        "The alignment statistic never enters the final vote. The hub scores each unique candidate over alternative tracks, once per station. A station may contain no signal, so its log evidence L is replaced with log(0.18 + 0.82 exp L) and capped at 43. The acceptance floor is 69 with a lead of 10 and a strict majority contributing at least 3 units each."
    )
    b.p(
        "The hub also reruns a smaller search with each radio removed. When a leading word has a distinct group of nonsupporters, it gives that group a search of its own. Competing words with enough independent support block release. One contrary solo is tolerated only with at least two-thirds support and confirmation without that station."
    )
    b.note(
        "We finalized this supplement after the main archive decision. We froze it separately before its own tests. It never rescored the Venus carrier. The robust score is a decision statistic and has no universal probability interpretation."
    )


def example(b, sample, rf):
    b.page("11    /    Case replay", "Tracing a decision back to each radio")
    b.p(
        "Case faint-000 is the first −32 dB pilotless injection in the field trial. It uses real 11:58 noise. All 22 synchronization intervals retained that noise. No radio’s local pilot menu had a solution within 1/3 second and 0.6 Hz of the injected track. The array selected +3 Hz at all seven sites."
    )
    b.fig(
        demo(sample),
        "Figure 3. Ranks of the recovered tones at each station. Radio 05 contributed negative evidence even at the common alignment. The six others supported the recovery. Run ./witness faint-000 to recreate the input and compare all 43 fields with the public trial row.",
    )
    b.p(
        "No full-precision or compressed solo even listed the target. The hub recovered all 77 bits from 57,344 application bytes. Each six-radio search found the same word without seeing the omitted radio. Case faint-003 missed. Both replays matched their original records, including the seven-packet digest."
    )
    b.heading("A separate check at the original sample rate")
    if rf is None:
        b.gap(102)
    else:
        low = min(x["snr_measured_db"] for x in rf["sites"].values())
        high = max(x["snr_measured_db"] for x in rf["sites"].values())
        outcome = (
            "recovered all 77 bits" if rf["exact"] else "did not recover the injected word"
        )
        b.p(
            f"We injected a separate word at 250,000 samples/s into copies of the first feed at each site, away from the echo. The injection omitted every pilot. The field commands {outcome}. Measured active-slot levels ranged from {low:.2f} to {high:.2f} dB for a target of −31 dB.".replace(
                "-31.", "−31."
            ).replace("-30.", "−30.")
        )
        b.p(
            "Rounding a weak sinusoid to the nearest integer biased its amplitude and could remove it entirely. We used stochastic rounding and kept the 0.25 dB tolerance. One raw solo and one packet solo also succeeded. This engineering check is outside the sensitivity study and cannot count as a network-only recovery."
        )
    b.note(
        "The complementary original-rate check for the likelihood-packet path used Dwingeloo noise, a −24 dB signal and all pilot slots. It recovered all 77 bits at a measured −23.87 dB. Neither development check establishes an archival detection."
    )


def closing(b):
    b.page("19    /    Reproduction", "What a repeat experiment must preserve")
    b.p(
        "The evidence covers two sky epochs. Randomized words occupy frequency slices of those records. They provide no additional observation days or instruments."
    )
    b.heading("Failure modes worth testing next")
    b.p(
        "A receiver can miss a signal outside its acquisition window or under a different scattering profile. The shared-tone proposal needs agreement within a fraction of a tone. Clipping and unrelated messages can defeat it. Common interference can make several stations agree on a wrong alignment."
    )
    b.p(
        "A field installation needs fresh controls across its own clock, noise and interference conditions. Run every candidate window, alignment, code search and rejection rule on each control. Include manual retries in that budget. Accidental duplicate checks cannot prove statistical independence or radio identity."
    )
    b.heading("Reproduction commands")
    b.table(
        ["Command", "What it does"],
        [
            ["./listen", "Generate and decode seven pilotless SigMF captures."],
            ["./witness faint-000", "Repeat one network-only injection in recorded noise."],
            ["./replay", "Fetch the checked receiver files and replay the archive."],
            ["./replay study", "Rebuild the original 1,715-case experiment."],
            ["./field-study", "Rebuild the 784-case supplement using the same inputs."],
            ["./interference-study", "Repeat the 720 post-failure control cases."],
            ["./diversity-study", "Repeat the 950 frequency-diversity trials."],
        ],
        [135, 385],
        size=9.0,
        step=19,
        left=(0, 1),
    )
    b.p(
        "Python, NumPy and SciPy handle acquisition and analysis. A C compiler builds the reference decoder and the bounded ordered search. Both run on CPUs. The standard-library audit in analysis/verify.py checks the four source manifests, input inventory, decisions, partitions, calibration and sensitivity points without downloading recordings."
    )
    b.p(
        "The release includes the frozen protocols, trial tables, packet digests, calibration maxima and post-seal seed reveals. Floating-point ties, wall clocks and timings can differ across computers."
    )
    b.heading("Observer credit")
    b.p(
        "We thank CAMRAS and the Dwingeloo Radio Telescope volunteers, Astropeiler Stockert, ASTRON and the Westerbork Synthesis Radio Telescope, and the e-MERLIN observers and engineers at Lovell, Mark II, Pickmere and Darnhall. We acknowledge Jodrell Bank Observatory, the University of Manchester and STFC support [8, 9, 13, 14].",
        9.55,
        13.6,
        8,
    )
    b.note(
        "The project redistributes no raw captures. Our analysis products and this paper are shared under CC BY-SA 4.0. The software is licensed under GPL version 3 or later. See NOTICE.md for upstream credit and data terms."
    )


def references(b):
    b.page("20    /    References", "Sources and implementation lineage")
    b.p(
        "The links give design precedents and primary sources. We did not benchmark these systems."
    )
    refs = [
        (
            "Singh et al.    Quasar, MobiCom 2021",
            "A Community-Driven Approach to Democratize Access to Satellite Ground Stations.",
            "https://swarunkumar.com/papers/quasar-mobicom2021.pdf",
        ),
        (
            "Noels et al.    EURASIP Journal on Wireless Communications and Networking, 2005",
            "A Theoretical Framework for Soft-Information-Based Synchronization in Iterative (Turbo) Receivers.",
            "https://doi.org/10.1155/WCN.2005.117",
        ),
        (
            "Yue et al.    arXiv 2309.12828, 2023",
            "Multiple Satellites Collaboration for Joint Code-aided CFOs and CPOs Estimation.",
            "https://arxiv.org/abs/2309.12828",
        ),
        (
            "Mahin Zaeem et al.    IEEE Communications Letters 30, 2026",
            "Distributed Receive Beamforming for Multi-Satellite Networks With Multiple Ground-Based Nodes Under Fronthaul Constraints.",
            "https://doi.org/10.1109/LCOMM.2026.3732808",
        ),
        (
            "Fossorier and Lin    IEEE Transactions on Information Theory, 1995",
            "Soft-decision decoding of linear block codes based on ordered statistics.",
            "https://doi.org/10.1109/18.412683",
        ),
        (
            "WSJT-X User Guide    Protocol specifications",
            "The Q65 modulation, punctured block code and synchronization pattern.",
            "https://wsjt.sourceforge.io/wsjtx-main_en.html",
        ),
        (
            "WSJT-X    Reference Q65 codec, revision 967c85a6",
            "Nico Palermo, Microtelecom and WSJT-X contributors. QRA implementation and encoding matrix.",
            "https://github.com/WSJTX/wsjtx/tree/967c85a6119110788b0df3782cf796485b2cee14/lib/qra/q65",
        ),
        (
            "CAMRAS    Earth–Venus–Earth 2026 receiver data",
            "Dwingeloo and Astropeiler Stockert recordings, open-data terms and receiver metadata.",
            "https://data.camras.nl/eve2026/iq/",
        ),
        (
            "CAMRAS    Additional receiver collection",
            "e-MERLIN and Westerbork recordings. See the release manifest for the exact allowlist.",
            "https://data.camras.nl/eve2026/iq/other/",
        ),
        (
            "CAMRAS    Q65 receive notebook",
            "Receive-side channelization, observing times, tuning conventions and Doppler correction.",
            "https://data.camras.nl/eve2026/eve2026_code/python/rx_q65.ipynb",
        ),
        (
            "Signal Metadata Format    SigMF",
            "Recording, capture and annotation conventions for complex receiver samples.",
            "https://sigmf.org/",
        ),
        (
            "National Radio Astronomy Observatory    ALMA Memo 591",
            "Low-bit quantization in radio interferometry. Efficiency is measured separately for this receiver.",
            "https://library.nrao.edu/public/memos/alma/memo591.pdf",
        ),
        (
            "ASTRON    Radio telescope facilities",
            "Operations of the Westerbork Synthesis Radio Telescope.",
            "https://www.astron.nl/telescopes/",
        ),
        (
            "e-MERLIN    Observatory and array overview",
            "Network and telescope context for the UK recordings.",
            "https://www.e-merlin.ac.uk/summary.html",
        ),
        (
            "JPL DE421    Ephemeris file used by the geometric predictor",
            "The software records the file hash in protocol/geometry.json and the source revisions in the replay guide.",
            "https://github.com/brunobord/skyfield-data/tree/281a151782adcf543c6ed2c8f1891dc17eaac0d2/skyfield_data/data",
        ),
        (
            "Wimmer et al.    Sensors 26, 6409, October 2026",
            "A Blind Architecture for Signal Combining in Distributed Satellite Communications.",
            "https://www.mdpi.com/1424-8220/26/20/6409",
        ),
        (
            "IEEE Transactions on Communications    University of Southampton repository, 2002",
            "Low-complexity erasure insertion for coded frequency hopping under partial-band interference.",
            "https://eprints.soton.ac.uk/257051/1/lly-lh-tc-june-2002-1.pdf",
        ),
        (
            "Bertsimas and Sim    Operations Research, 2004",
            "The Price of Robustness. Bounded uncertainty in linear optimization.",
            "https://www.mit.edu/~dbertsim/papers/Robust%20Optimization/The%20price%20of%20Robustness.pdf",
        ),
    ]
    for j, ref in enumerate(refs, 1):
        b.reference(j, *ref)
    b.gap(10)
    b.note(
        "All original observations are credited to the teams listed on the preceding page. This software was developed independently of them. Links to the public experiment can reveal its known message. No link content is loaded by the decoder."
    )
