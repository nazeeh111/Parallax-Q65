# Parallax-Q65

Parallax lets weak radio telescopes search for one Q65-120B message together.
Each radio sends **8,192 bytes**. The coordinator can recover an alignment
that every radio discarded locally, even when the signal disappears during
all 22 synchronization slots.

**The Venus archive test was a miss.** None of the 69 searches accepted
a message from 11:51 or 11:58 UTC on 17 October 2026, their repeats or
the array without Lovell. In a separate blind test at −32 dB per site,
the hub recovered **60 of 64 simulated pilotless messages** in recorded
telescope noise. All 60 passed the strict individual-radio exclusions.

[Read the paper](paper/Parallax-Q65.pdf) · [Inspect the sky results](results/archive.json) ·
[Check the data](results/README.md) · [Run a new blind challenge](docs/challenge.md)

**A continuous carrier fooled the original receiver in all 32 line controls.**
Use `./replay` to reproduce that receiver, including its failures.
The field command `./listen` adds narrowband filters and checks whether
the evidence for a word depends on just a few frequencies.

## Try it

Use a Unix-like system with Python 3.12, a C compiler and Make. The first
run can install NumPy and SciPy in a local environment. No GPU, accounts
or telescope downloads are needed for the demonstration.

```sh
git clone https://github.com/nazeeh111/Parallax-Q65.git
cd Parallax-Q65
./listen
```

This generates seven simulated SigMF recordings and runs the complete
station and hub commands. The default example recovers all 77 bits.
No packet alone decodes. All seven reduced arrays recover the same
word after leaving one radio out.

![Simulated pilot outage. Seven widely separated local frequency peaks move to a common alignment. The colored strips show the rank of the recovered data tone at each radio.](docs/pilotless.svg)

Open the printed path to `report.html` to inspect any station, compare time
and frequency offsets or export the JSON evidence. The report works offline.
An [example report](docs/example.html) is included for local viewing.

### Reproduce one published trial

```sh
./witness faint-000
```

This reconstructs the first −32 dB pilotless test using the original
11:58 receiver noise and the published random seed. The first run
can fetch **5.213 GB** of receiver IQ. In the
[offline report](docs/faint-000.html), all seven local pilot searches
missed the injected track. The array picked +3 Hz at every site.
Radio 05 actually contributed **negative** evidence. All seven
leave-one-out runs recovered the same word. Compare with
`./witness faint-003 split-000` for a miss and a disagreement.
These are replications of the [second study](protocol/field.md).
Use [a new challenge](docs/challenge.md) for unseen messages.

### More commands

| Goal | Command |
|---|---|
| Check an unfamiliar folder of simultaneous SigMF pairs | `./listen check captures` |
| Run the field receiver on those recordings | `./listen run captures -o observation` |
| Check that decision from packets alone | `./listen audit observation` |
| Recover the pilotless example under a drifting carrier | `./listen demo jammed` |
| Try two wobbling carriers, with and without a pilotless word | `./listen demo crowded` and `./listen demo flutter` |
| Check that a steady carrier produces no release | `./listen demo carrier` |
| See a stronger false pilot at each radio | `./listen demo diversion` |
| See why two competing groups trigger a refusal | `./listen demo split` |
| Reproduce the Venus result with the frozen receiver | `./replay` |
| Make a new two-party exercise from the receiver cache | `./challenge practice -o work/practice` |
| Check four proposed blank bands in your own wideband recordings | `./challenge bands captures --offsets=-960,-480,480,960 --check` |
| Audit the released verdicts without any recordings | `python3 analysis/verify.py` |
| Recompute the numerical tables from the trial records | `python3 -m analysis.recheck` with NumPy |

[Field guide](docs/field.md) · [Packet layouts](docs/wire.md) ·
[Reproduction instructions](docs/reproduce.md)

The `./listen audit` command reruns the receiver **before opening the claimed result**. For a
recovery it checks the codeword, adds up the station contributions and
measures tone order a second way. An observer can check a result with
the packets and decision file alone. The original recordings stay local.

## Why keep a little waveform?

The first receiver sends several competing timing and Doppler solutions.
A second design spends the same budget on a narrow complex waveform,
a gap mask and six synchronization hints. The coordinator can then revisit
samples that never made it into the local shortlist.

For each possible timing, drift and fractional frequency, the coordinator
asks how much better **one unknown tone** explains all the radios than
letting each radio choose its own. A single confident radio surrounded
by uniform noise contributes zero to this agreement statistic. The code
then distinguishes carrier shifts separated by a whole tone.

Each station contributes once to the word score. An extra search checks
whether the radios opposing the leader carry another word. Read
[the derivation](docs/method.md) or run a [fresh blinded comparison](docs/challenge.md)
with one computer holding the answers and another receiving only packets.

## What the telescopes recorded

The original receiver used the two 17 October 2026 Earth–Venus–Earth
epochs at 11:51 and 11:58 UTC. Its [frozen design](protocol/design.md)
covers tuned individual dishes, fixed alignment, averaging, power stacking,
centralized complex samples, repeats, a six-station array and seven packet
formats. All 69 searches ran on every control case.

![Measured exposure and family-adjusted pilot ranks. Four stations have only 28 of 63 data intervals at 11:51. Every station has all 63 at 11:58.](docs/observations.svg)

Lovell crossed its individual pilot threshold twice. Its family-adjusted
pilot values were 0.030 and 0.040, above the 0.010 threshold. None of the
69 searches passed the family pilot gate or accepted a codeword.
A checksum by itself does not establish a decode.

The one-command replay downloads **10.426 GB** of receiver IQ from the
[CAMRAS archive](https://data.camras.nl/eve2026/iq/) and its
[additional receivers](https://data.camras.nl/eve2026/iq/other/).
For a local copy run `./replay archive --iq /absolute/path/to/iq`.
Effelsberg, transmitted audio and message hints are excluded throughout.
The [separate field experiment](protocol/field.md) never rescored the target.

## Controlled experiments

The [trial tables](results/README.md) separate operational decodes from
detections and weaker candidate thresholds. The injected messages are
random 77-bit words carried by simulated signals in recorded telescope noise.
The main sensitivity curves use the same nominal 1% candidate risk for
each estimator. Their measured false-alarm counts and uncertainty are
reported separately.

At −32 dB per radio, the four-map receiver recovered **96 of 128**
injected messages in the 11:51 noise and **128 of 128** in the 11:58
noise. Respectively **95** and **127** also passed the single-station
veto. Each of the 299 blank control cases produced at least one
checksum-valid proposal across the searches. None passed the full word gate. Seven blank
cases crossed the pilot threshold (2.34%, 95% interval 1.14–4.75%).

| 8 KiB packet | 11:51 half recovery | 11:58 half recovery |
|---|---:|---:|
| Two 8-bit maps | −32.38 dB | −33.67 dB |
| Four 4-bit maps | **−32.50 dB** | **−33.84 dB** |

The four-map gains were 0.12 dB (95% paired interval 0.06 to 0.21)
and 0.16 dB (0.07 to 0.28). Both four-map searches triggered on 2 of
299 blanks at the weaker matched candidate cut. The original two-map
searches triggered on 1 and 0 respectively. These are matched **nominal**
rates. The observed rates differ.

We also checked [every possible calibration split](results/calibration-splits.csv)
of the 498 ordinary blank pairs. This gives exactly 1% average blank
triggers for each method. The gains stayed at 0.12 and 0.16 dB. **Without
Lovell at 11:58, the gain was only 0.01 dB** (−0.05 to +0.07). This
follow-up reuses recorded scores. The original decisions stand.

At **4,160 bytes**, two 4-bit maps needed only 0.08 dB more signal
in the first epoch (95% paired interval 0.03–0.15) and 0.20 dB more
in the second (0.11–0.31) than four 4-bit maps. This cheaper option
triggered on 2 and 1 of the 299 blanks at the matched candidate cut.
It is part of the original study and shares its interference limitation.

![Measured signal levels for 50% recovery of injected messages at several byte budgets, with paired bootstrap intervals.](docs/sensitivity.svg)

```sh
python3 analysis/explore.py --epoch 1158 --snr -32 --max-bytes 4160 --gate matched
```

### What happens when the pilots vanish?

A separate test used new random words, one feed per telescope and
recorded 11:58 noise from 64 additional frequency slices. Every pilot
interval kept its original noise. The coordinator received seven
8 KiB waveform packets.

| Per-radio level | Local menus alone | Hub, all bits correct | Strict network only |
|---|---:|---:|---:|
| −30 dB, primary endpoint | 0/64 | 64/64 | 28/64 (32.3–55.9%) |
| −32 dB, paired stress test | 0/64 | **60/64** | **60/64 (85.0–97.5%)** |

Intervals are 95% Wilson bounds. The strict count excludes any individual
success, any converged verified solo word, or even the target appearing in
one radio’s candidate list. Stronger signals give solo receivers more
chances to succeed. In **39 of 64** weak trials, the hub passed this rule
even though no local pilot menu contained a track within 1/3 s and 0.6 Hz
of the true one.

The data-only route missed all 64 trials with independent large clock and
frequency errors. The complementary local routes recovered those messages.
This is a measured reason to keep both. These 784 tests predate the
[interference safeguards](protocol/interference.md). No field method was
run on the Venus carrier.

### When interference looks like a word

In the original controls, a steady carrier led to checksum-valid false
words that both encoders reproduced. Every one of the 1,569 incorrect
releases across those controls used a single data tone. A follow-up
tested coherent carrier subtraction at each station and a veto on words
with too little evidence for the **order** of the tones.

With a sweeping carrier over a −30 dB message, the waveform receiver
improved from **32/96 to 96/96** exact recoveries. The paired gain was
66.7 percentage points (95% interval 57.3–76.0). The safeguards withheld
every stationary and steadily sweeping carrier-only case. A periodically
changing phase still fooled the waveform receiver **4/96** times and
the maps **2/96** times. Five distinct cases failed.

The field receiver now also filters persistent power along a moving
frequency track. The hub insists that the tone-order test survive loss
of **any three data frequencies per radio**, with different frequencies
allowed at each site. In `report.html`, try **First failure** to see the
limit on a particular word. The test holds timing, scale and word fixed.
It never searches for another candidate after a veto.

![The pilotless example survives any 14 frequency deletions per radio. With 15, the worst array score falls below five.](docs/deletion.svg)

### Does the protection work on fresh receiver noise?

We froze the new receiver and ran [950 cases](protocol/diversity.md)
on earlier samples from the same observations. The first three rows
below share 64 new words and noise slices. Each radio receives a signal
at a nominal −32 dB during active slots.

| Signal in recorded noise | Previous waveform, exact | Final waveform, exact | Final waveform, strict network only |
|---|---:|---:|---:|
| All pilots, no added interference | 64/64 | 64/64 | 56/64 |
| All pilots, wobbling carrier | 16/64 | **64/64** | **29/64** |
| No pilots, same carrier | 2/64 | **62/64** | **30/64** |

The primary mixed-signal comparison gained 75.0 percentage points in
exact recovery (95% paired interval 64.1–85.9). The moving notch supplied
the gain. The frequency veto alone rejected every carrier-only error in
this test. A solo that returned a different word still disqualified a
strict hit. [Why the counts differ](results/README.md#why-exact-and-strict-counts-differ)

The final waveform receiver withheld all 299 ordinary blanks and all 299
wobbling carriers without a message. Each zero count gives a one-sided
95% upper bound of 0.997% under the binomial model. The conditions reuse
the same 299 slices. **The optional map receiver still released a word on
13/32 split arrays.** The default waveform receiver withheld all 32.
Keep the waveform format when different stations may be hearing different
messages. The upper bound for 0/32 is 8.94%.

[Performance and uncertainty](results/sensitivity.csv) ·
[Field experiment](results/field-summary.json) ·
[Interference experiment](results/interference-summary.json) ·
[Frequency diversity](results/diversity-summary.json) ·
[Validation checks](docs/testing.md)

## Credit and license

We thank **CAMRAS** and the Dwingeloo Radio Telescope volunteers,
**Astropeiler Stockert**, **ASTRON** and the Westerbork Synthesis Radio
Telescope, and **e-MERLIN** at Jodrell Bank, the University of Manchester,
Lovell, Mark II, Pickmere and Darnhall. We credit the WSJT-X contributors,
Nico Palermo and Microtelecom for the reference Q65 code.

The receiver is [GPL-3.0-or-later](LICENSE). The report, figures and our
derived measurements are shared under CC BY-SA 4.0. No raw observations
are included. See [attribution and reuse](NOTICE.md) and
[how to cite the software](CITATION.cff).
