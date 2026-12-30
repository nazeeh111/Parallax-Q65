# Run a fresh blind test

The public answer and released test seeds make an exact replay possible.
They also let a receiver designer know what to expect. For a fresh test,
use separate evaluator and decoding computers. Only the evaluator has the
new randomization key, clean noise and case labels.

## Practice with the CAMRAS receiver cache

After `./replay fetch`, run the following commands on one computer. Use a
new folder and output names each time. For an existing archive outside
the default cache add `--iq /absolute/path/to/iq` to the first command.

```sh
./challenge practice -o work/practice
./challenge solve work/practice/packets -o work/practice-return.json
./challenge audit work/practice/packets work/practice-return.json
./challenge grade work/practice work/practice-return.json -o work/practice-score.json
```

The evaluator extracts the first receive feed at each site at 11:58 UTC.
It produces four equal-sized windows at −7,100, −5,300, +6,100 and +7,900 Hz
after geometric correction. These are the four development bands from the
original protocol. The command verifies each recording digest and creates
two new random messages, inserted at −30 dB by default, with no pilots.
The remaining two cases are blank. Use `--with-pilots` for ordinary Q65
or `--db` to change the nominal power. Only the evaluator needs recordings.

The raw captures have been used for engineering and the sample is tiny.
This exercise checks an installation and lets two teams rehearse the
exchange. It is separate from the published rates. For an independent
test, use fresh recordings and the instructions below.

## 1. Evaluator

Choose one of the following input layouts before inspecting any scores.

### One wideband recording per station

If everyone recorded the same event with spare bandwidth, select a set of
known blank channels beforehand. One command can then prepare all cases.
The following example uses four frequency offsets from the predicted
carrier. Replace these with suitable channels for your observation.

```sh
./challenge bands captures --offsets=-960,-480,480,960 --pilotless --check
./challenge bands captures --offsets=-960,-480,480,960 --pilotless -o trial
```

Use the same [tracking options](field.md) as `./listen run`. You can
specify a common received UTC arrival and carrier even if the radios
recorded at different sample rates, frequency centers or start times.
Use exactly the same settings in the preview and generation commands.

Offsets are whole Hz from the predicted sync tone **after** any inversion.
Supply an even number from 2 to 1,024. Leave at least 256 Hz between
offsets and between each offset and zero. Each projection has a nominal
192 Hz complex band. The preview verifies tuning limits, time origins
and distinct input fingerprints. It cannot check whether the channels
are free of live traffic. Keep away from other signals, passband edges,
known interference and the full drift range of the target.

The program channelizes the requested bands separately and draws one
trial per band. It rereads each capture per band. The order, mapping,
offsets and labels stay with the evaluator. Every individual trial uses
one packet per radio. The frequencies share a recording, so interference
and hardware behavior can be correlated. The scorecard flags this case.
The reported binomial intervals assume independent trials and may then
be too narrow. Use separate observations to test generalization in time.

### Multiple independent time windows

Collect blank receiver windows that do not overlap. Use an even number of
folders, each containing one event and the same number of radios. See the
[SigMF conventions](field.md). A window must not contain a transmission
you intend to count as a negative. Prefer independent times and observing
conditions. The program rejects exact feed reuse. It cannot tell whether
different files contain overlapping material.

```sh
./challenge make blank-01 blank-02 blank-03 blank-04 --db -30 --pilotless -o trial
```

Choose 2 to 1,024 noise windows with 2 to 16 radios each. By default the
mixer expects the central 120 s to start at the first sample, with the
nominal first Q65 slot at second 3 and the synchronization frequency at
−48 Hz relative to the capture center. Use `--start` and `--tone-hz` for
another blank band. Every input is channelized locally before injection.
Half the windows receive independent uniform 77-bit words. Half retain the
measured noise. Remove `--pilotless` to include ordinary Q65 sync tones.

### What to keep private

The generator draws a fresh 32-byte random seed. It shuffles window order,
positive positions and radios. Each positive has a common residual offset
within ±1.4 s, ±6 Hz and ±0.008 Hz/s, plus per-site jitter and ±0.75 dB
variation. It models independent fading with 0.10 to 0.24 Hz Gaussian
width and a broader component. The nominal SNR is measured during data
slots relative to noise in 2,500 Hz. The test does not claim to reproduce
all effects of propagation or analog receiver hardware.

**Keep `trial/private-answers.json` private.** Record the printed challenge
digest before scoring. Share only `trial/packets/` with the decoder,
using your own transport. It contains a manifest, the digest of the salted
answer ledger and one 8,192-byte packet per radio and event. Packets are
measurements and may be sensitive. Share them only with authorization.

## 2. Decoding team

Use the same reviewed software on a machine with only the packet directory.
No archive data or test key is required.

```sh
./challenge solve packets -o submission.json
```

The portable challenge uses the `parallax-quiz-4` format. It includes the
coherent carrier fit, moving notches, order check and frequency deletion
test. Each manifest binds the receiver digest from `protocol/diversity.json` and the
[portable exercise code](../blind/core.py). Keep the same source revision
on both computers. Feed identifiers come from the blank channel **before**
injection and are made private to each exercise using its random seed.
The packet set rejects duplicate feed labels and reused event tags.
Use `./field-study` for the earlier 784-case comparison.

The solver checks the exact file sizes and digests, then applies the full
field search to every case, without importing the injection generator.
It records a recovery or abstention for every event. If interrupted, rerun
the same command. The solver verifies the packet set and its saved
checkpoints before continuing. Keep the checkpoints local. Return the
complete submission to the evaluator before seeing any labels.

## 3. Check the submission before opening the key

A third party can run a cold replay with only the two public inputs.

```sh
./challenge audit packets submission.json
```

The audit ignores checkpoints, never reads the answer key and verifies
the number of proposals, assignment counts, solo vetoes, checksums,
abstentions and payloads case by case. It reports every differing case.
On other numerical platforms a tie can change a work count. Review any
difference before accepting a result. Compare the printed submission
digest with the scorecard to ensure the same submission was graded.

## 4. Evaluator

```sh
./challenge grade trial submission.json -o scorecard.json
```

The grader checks the challenge key, submission identity, completeness,
CRC, two encoders, and exact bit agreement. An accepted word that differs
from the target counts as a wrong release. Any accepted word on a blank
counts as a false alarm. The scorecard gives counts and two-sided 95% Wilson
intervals. With two negatives, even zero false alarms leaves a very wide
interval. Use many independent controls for meaningful risk estimates.

The exclusion of solo successes in this portable test covers **packet
solos**. The main field study also used full-precision individual searches.
The manifest detects changed bytes, while neither it nor an unsigned JSON
submission authenticates a team or proves what code it ran. Credible
comparisons need separate custody, an agreed search budget, a recorded
challenge digest and the full submission.

No part of this tool uploads inputs or answers. For a local dry run use
`trial/packets` in step 2. This exercises the process separation with one
operator. An independent evaluation requires a different custodian.
