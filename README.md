# Parallax-Q65

**Decode a weak radio message together when every telescope misses it alone.**
Parallax is an open-source CPU receiver for Q65-120B, a digital mode used in
amateur radio. Each station sends **8 KiB** for a two-minute transmission.

[Try the receiver](#try-it) · [Take a radio offline](docs/experiment.md) ·
[Read the paper](paper/Parallax-Q65.pdf) · [Audit the results](results/README.md)

![One simulated message in recorded telescope noise. Seven local frequency peaks span nearly 18 Hz. The array selects +3 Hz at every radio and recovers all 77 bits. No radio decodes alone.](docs/array.svg)

**The Venus archive test was a miss.** No accepted message or statistically
significant detection survived the full search across both observing times,
their repeats or the array without Lovell. [See the 69 decisions](results/archive.json).

**The figure shows a separate blind test.** We added random messages to
recorded telescope noise and removed all 22 synchronization tones, called
pilots. At −32 dB per radio, the array recovered **60 of 64** messages.
No individual receiver recovered any of them. Even the correct alignment was missing
from every local shortlist in 39 of those recoveries.
[Read the test conditions and uncertainty](docs/findings.md#what-happens-when-the-pilots-vanish).

## Take a radio offline

On the first of those trials, radios **02, 03 and 07** recovered all 77 bits.
What happens if you add **05**?

<details>
<summary><strong>Reveal the result</strong></summary>

The receiver withholds the message. The leading score falls from **78.64**
to **65.74**, below the required 69. Each new group estimates timing and
frequency again. Removing 05 brings the message back.

Of the 35 possible trios, six recovered the word. Every six-radio group
succeeded. These comparisons reuse one observation. They show how this
particular recovery depends on the array.

</details>

[Explore the 127 groups](docs/experiment.md) or download
[the interactive report](docs/subsets.html) with GitHub’s **Download raw file**
button. Open the HTML file locally and choose **Try a reversal**.
The report contains every group’s decision. It works offline without Python.

## Try it

On a Unix-like system with Git, Python 3.12, Make and a C compiler, run

```sh
git clone https://github.com/nazeeh111/Parallax-Q65.git
cd Parallax-Q65
./listen
```

The first run can install NumPy and SciPy locally. This demo generates seven
simulated SigMF recordings and builds the receiver from source. It uses no
telescope downloads. Look for **77 of 77 bits**, **0 of 7** individual packet
decodes and **7 of 7** matching results when one station is left out.
Open the printed path to `report.html` to inspect each radio.

| What you want to do | Command |
|---|---|
| Try a moving interferer with a message, then without it | `./listen demo crowded` and `./listen demo flutter` |
| Check a folder of simultaneous recordings | `./listen check captures` |
| Run the field receiver on those files | `./listen run captures -o observation` |
| Verify the result using only packets and the decision file | `./listen audit observation` |
| After a recovery, check every smaller group of radios | `./listen subsets observation` |
| Verify the published tables without downloading recordings | `python3 analysis/verify.py` |

[Field guide](docs/field.md) · [Wire formats](docs/wire.md) ·
[Run a new blind test](docs/challenge.md) · [Installation and reproduction](docs/reproduce.md)

## Why keep a little waveform?

A receiver can throw away the useful signal by committing to the wrong
frequency too soon. The field receiver sends a compressed waveform, a
record of gaps and six timing and frequency estimates. The hub asks which
alignment makes the radios agree on one unknown tone in each data slot.
The Q65 error-correcting code helps resolve the remaining frequency ambiguity.

A single confident receiver surrounded by uniform noise contributes zero
to that agreement statistic. Each station contributes once to the final
word score. A separate check looks for groups hearing different messages.
[How the algorithm works](docs/method.md)

## Reproduce one published trial

```sh
./witness faint-000
```

This recreates the figure above from **5.213 GB** of receiver recordings
and a published random seed. It checks 43 fields including the packet
digest. Try `./witness faint-003 split-000` for a miss and a disagreement.
Add `--subsets` to a single successful case to regenerate the interactive
group report. These are replications of the [second study](protocol/field.md).

## What the telescopes recorded

```sh
./replay
```

The frozen receiver processes **10.426 GB** from the
[CAMRAS archive](https://data.camras.nl/eve2026/iq/) and
[additional receivers](https://data.camras.nl/eve2026/iq/other/).
It tests 11:51 and 11:58 UTC on 17 October 2026 independently, then repeats
and the network without Lovell. We excluded Effelsberg, transmitter audio
and message hints. The newer receivers never searched the Venus carrier.

Lovell’s pilots crossed its individual threshold twice. After accounting
for the full search, the values were 0.030 and 0.040, above the 0.010
cutoff. [Inspect every station](results/stations.csv) or
[see which intervals were missing](docs/observations.svg).

## Controlled experiments

| Question | Measured result |
|---|---|
| Can we halve the bandwidth? | At 4,160 bytes the two-map receiver needed 0.08 dB and 0.20 dB more signal than the 8 KiB four-map receiver at matched nominal risk. [Intervals and controls](docs/findings.md#controlled-experiments) |
| Can a checksum pass on interference? | A steady carrier fooled the original receiver in **32/32** controls. [What went wrong](docs/findings.md#when-interference-looks-like-a-word) |
| Did the new filter help? | Against a wobbling carrier the field receiver improved from **16/64 to 64/64** exact recoveries. **29/64** passed every solo exclusion. [Why the counts differ](results/README.md#why-exact-and-strict-counts-differ) |
| How often did the final waveform receiver release a false word? | **0/299** ordinary blanks and **0/299** wobbling carriers. Each one-sided 95% upper bound is **0.997%** under a binomial model. The conditions shared noise slices. [All controls](docs/findings.md#does-the-protection-work-on-fresh-receiver-noise) |

Use **`./listen` with the default waveform format** for new observations.
The optional maps released a word in 13 of 32 tests with competing
messages. The waveform receiver withheld all 32. All four studies use
recordings from one observing day. [Limits and validation](docs/testing.md)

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
