# Decision before scoring

This is a local analysis plan for public observations. It is neither an
external registration nor a claim of first discovery. The intended use is
reproducible research on weak-signal reception. The project maintainer is
responsible for any scientific submission. No sky observation here is new.

## Boundary and primary question

Can a CPU hub recover all 77 payload bits from one 17 October 2026 Q65-120B
transmission using at most 8192 application bytes per dish when every
participating dish fails the tuned individual test? A secondary, stronger
case requires absence of even an individually significant pilot detection.
Failure to demonstrate either criterion must be reported.

Use Dwingeloo, Stockert, WSRT, Lovell, Mark II, Pickmere and Darnhall.
Include every listed receive feed for 11:51 and 11:58 UTC, 26 in total.
Exclude Effelsberg completely. The simulator, acquisition, decoder and
scorer may never use a public answer, expected text, callsign database,
payload type template, a priori payload bits, a transmitter recording or a
previous epoch's proposed word. The release describes a known public
experiment. Only the random challenges are blind to the receiver. A public
reference may be used after decisions are fixed, only to check an accepted
word. Do not render rejected words.

The support set for engineering included WSJT-X protocol and C sources,
the observer's receive-side timing, frequency and instrument descriptions,
published geometric predictions, recording headers and the first second
of one feed for format verification. Four designated off-channel bands
(-7100, -5300, 6100 and 7900 Hz after geometric correction) and synthetic
signals informed development. These are separate from the scored bands.
We tested the original paired maps, four-bit alternatives, independent
information sets and a score-gap rule before the freeze. The four-map design
used here was selected after preliminary development comparisons. No
receiver output for the echo band or test scores informed the selection.
Hashes and channelization of off-channel data are permitted before the lock.

The prediction is that preserving timing and frequency alternatives lets
independent data and code constraints improve recovery relative to fixing
one alignment. Rivals are single-dish dominance, pilot-only detections,
a repeat gain, generic power integration, extra decoder trials, a spurious
line, nonrepresentative noise and accidental CRC matches. Record every
comparison even if the primary claim fails. Comparing algorithms with
different candidate budgets cannot isolate a causal effect of message passing.

## Acquisition

Use the published time grid. The two transmit file epochs are 11:51:22 and
11:58:23 UTC. Add 1.0 second of lead-in and a 1000 Hz base tone. The RF
reference is 1299.650 MHz. Use a two-leg moving-endpoint geometric delay
and Doppler polynomial in receiver seconds from DE421. See geometry.json
and the generator. Allow for motion during flight and the RF offset.
Use a single complex little-endian int16 stream per file at 250 kS/s.
Reject any mismatch with streams.json. Whitelist time, frequency, format
and no-data spans. Never parse a filename, description or polarization
comment as a clue about the message. Exclude 0.125 s around each gap and
erase every overlapping dwell. Two feeds of a dish form one observation.

Process 120 s starting 3 s before expected arrival. The one-second
overlap-save blocks use 0.125 s of context on both ends. Mix to 192
complex samples/s, sync centered at -48 Hz. This is a local operation.
The station estimator takes one anonymous array. The worker receives two
lists of anonymous arrays with the same shuffled order and the omission
index. It imports neither the acquisition catalogue nor the challenge
generator. Timing registration is local to the observation. The hub has
no IQ in a packet comparison. Fingerprints reject duplicate feeds across
all the packets in a job. They are accidental-duplication checks.

## Frozen search budget

* Use 85 symbols of 256 channel samples. The 22 protocol pilot slots and
  63 data slots are disjoint at a selected alignment. Normalize receiver
  noise, limit impulse amplitude to four noise units, whiten the paired
  feeds and estimate a pilot polarization with shrinkage. Use only the
  pilot carrier of interior data dwells to estimate persistent interference.
* Evaluate 11 lags from -5/6 to +5/6 s in 1/6 s steps, 25 residual
  midpoint shifts from -2.25 to +2.25 Hz in 0.1875 Hz steps, 3 drift
  hypotheses (0 or +/-0.375 Hz across each half-frame, rounded to bins)
  and two spectral profiles. This is 1650 pilot scores per observation.
  The Gaussian timing and frequency penalty and the candidate separation
  are in station.py. Keep up to six pilot modes plus the nominal alignment.
  Report counts of live dwells for the top mode.
* Compare two 63 by 64 maps with 1, 2, 4 or 8 bits each, and four maps
  with 1, 2 or 4 bits. Each frame has a 128-byte header including
  fingerprints, scales, model fields and a transport CRC. One aligned
  8-bit map costs 4160 bytes. No catch-up requests or side tables.
  The primary setting is four 4-bit maps (four4). The original two-byte-map
  design (pair8) is a prespecified secondary comparison.
* Per grouped packet estimator use at most four 32-iteration no-hint QRA
  calls on hard pilot choice, geometric mean, externally reweighted mean
  and externally reweighted hard choice. Skip exact duplicate inputs. The
  code feedback pass excludes the entire observation being updated.
  Use 10 iterations per eligible observation and no outer loop. Skip a
  nearly certain prior (maximum over 0.995). One posterior ordering can
  use a further seven iterations. Do not add the old and new maps.
* For each independent information set, solve for 15 GF(64) symbols,
  including both punctured check symbols, from 15 distinct full-rank
  received rows. Skip ties. Enumerate up to three substitutions with
  four choices per row, at most 13276 assignments per basis. Retain the
  first 48 passing the padding and CRC residual test. Use up to three
  channel orderings plus one posterior ordering per packet job. The
  reference C accumulator and independent polynomial and matrix path
  must agree on the complete 63-symbol word and inferred CRC-12.
  No message syntax check can promote a candidate.
* Tune each single dish on six modes and nominal, with a 1.5 multiplier
  on the first three and nominal in addition to native likelihoods.
  This costs at most eleven 40-iteration calls and seven bases per dish.
  Compare the first alignment alone, a pilot mean without feedback,
  nominal alignment, feed-averaged power stacking, two-repeat averaging
  at each dish and a centralized raw-IQ reference. The latter pools pilot
  surfaces before selecting four common alignments plus nominal, then
  re-extracts from complex samples. It has at most seven 45-iteration
  proposals and seven bases. The power baselines have two temperatures
  and up to two orderings. Matched false alarm does not match CPU cost.
* Process the two epochs separately in chronological order. Only then
  combine the two repeats as a common-message hypothesis. Run the
  no-Lovell analyses of both epochs and the repeats. The 69 estimators
  enumerated in protocol.py form a single search family per paired case.
  Fixed-loop early convergence inside the reference decoder is allowed.
  No expansion after a miss. No stopping the study early for success.

## Decision rules

For each proposed word, normalize each row against a uniform unknown
tone. For each observation, sum log evidence over the word within each
alignment, then average the resulting likelihoods with the original
pilot-based probabilities. Add the log of that average once per
observation. For power comparators use the normalized stacked table.
Data-assisted realignment can generate proposals but cannot add evidence.
Repeated proposals for the same word count once. Define the word score
as the maximum over the entire verified list (-1e9 for an empty list).

Use 199 calibration groups. A strict exceedance of their second largest
score is a nominal one-percent rank test, including the test case in
the denominator. Use per-estimator word-score cuts for matched risk
curves. This operating point deliberately tests false candidates.
Report the realized negative-control frequency separately. A mere
list match is never an operational decode.

Use a separate family-wide maximum over the 69 word scores for archive
and operational acceptance. Require all of the following.

1. Pass CRC, the protocol pad bit, and independent re-encoding.
2. Exceed the family calibration cut and have at least 69 natural-log
   evidence units.
3. Beat every distinct searched runner-up by at least 10 units.
   If the list has only one word, no separation test is needed.

Pilot detection is separate and is never a substitute for decoding. The
pilot statistic is the sum of the best penalized local pilot scores, or
the maximum pooled score for the central reference. Subtract three units
per observation and divide by the square root of the observation count
before taking the 69-way maximum. Apply the same strict rank test to that
maximum. Also record unadjusted, per-estimator detections for diagnostics.
The pilot and word families are separate endpoints.

A primary network-only candidate requires a single epoch at four4 to
pass operational acceptance. Veto that designation if any participating
single obtained a word at the fixed margin and score floors, any
converged CRC-valid QRA word or the same word anywhere in its verified
list. A public-archive success also needs comparison to the transmitted
bits after scoring. Report every solo, repeat and omission outcome.
No finite search proves impossibility for a dish or for a different receiver.

## Holdout, uncertainties and failure modes

Channelize 658 distinct off-frequency slices 204 Hz apart, excluding the
echo neighbourhood, zero IF and development slices. The fixed seeded
permutation in corpus.py selects 199 calibration pairs, 299 held apart
from calibration for testing, 128 injection pairs and 32 stress-control
pairs. Each pair retains the same band's seven telescopes at both times.
Record the maximum over the actual search on every control. Add two
stress conditions on the final 32 pairs. One has valid pilots with
uncoded, independent uniform data symbols shared across stations. One
has a continuous narrow line. These are separate failure probes.

After the receiver hash is fixed, draw a 32-byte random test seed in
the evaluator and publish its SHA-256 commitment locally before scoring.
For each of 128 held-out noise pairs draw an independent uniform 77-bit
message. Use the upstream encoder and continuous-phase tones, independent
complex fading with Gaussian spectral standard deviation 0.08 to 0.40 Hz
and a weaker wide component, random polarization, common epoch offsets,
individual clock and frequency errors, +/-1 dB station variation and
the recorded gaps. Alternate two residual-error ranges, 64 cases each.
Use all nine nominal levels (-36, -34, -33, -32, -31, -30, -29, -28,
-26 dB in 2500 Hz). Reuse draws across levels and algorithms within
a pair. Inject into channelized real noise before synchronization.
This conditions on the RF front end. A separate development test checks
injection at the original rate. Match all 77 bits for injection credit.

Seal all 1715 case records before revealing the random seed and grading.
The receiver is blind by process interface. This is a local commitment,
not an externally administered challenge. If interrupted, verify the
source, runtime, input and completed record hashes before resuming. Keep
failed checks visible, report deviations and distinguish any later
exploration from the frozen study.

Show hit counts, 95% Wilson intervals and paired bootstrap intervals
for differences and 50% sensitivity. Estimate sensitivity by monotonic
least squares on the measured fractions and linear interpolation in dB.
Resample whole paired noise cases and calibration groups together across
methods using 2000 bootstrap draws. Do not extrapolate outside the tested
range. Also report the number of finite crossings. The effective unit is
a frequency slice pair, never a tone, station or repeated SNR level.
Intervals assume exchangeable slices. Common interference and only
two sky epochs limit generalization. With 299 validation groups, zero
events only bounds the one-sided 95% binomial rate near one percent.
Do not claim a measured zero rate or an archive success from injections.
