# Follow-up after the continuous-tone failure

This is a new interference experiment. Its parent protocols and their
decisions are unchanged. The main study produced false words on every
one of the 32 continuous-tone groups, including all 32 for each primary
epoch. Across the complete search, all 1,569 false releases on these
controls encoded a single distinct data tone. These results motivated the
follow-up. No new method will run on the Venus carrier. This experiment
does not repair the original false-alarm record.

## Question

Can a station remove a strong coherent carrier before compression, and
can a hub refuse a candidate that has no evidence of data modulation?
The primary performance comparison is paired exact recovery on the
96 mixed cases using the 8,192-byte waveform packet, with both protections
versus neither. The safety endpoints count any final release on blank,
fixed, sweeping or periodically modulated interference separately. A
secondary comparison uses 8,192-byte four-map packets. Every condition
and both intermediate ablations are reported. The comparisons are
exploratory extensions after identifying a failure, each with a fresh
locally committed validation set.

## Two additional operations

At the station, standardize the paired feeds with their common gap mask.
Search at most one coherent chirp over 25 slopes from −0.012 to +0.012
Hz/s, spacing 0.001 Hz/s, with a twofold zero-padded 120 s transform
and frequencies within ±61 Hz. Add power across feeds and divide by
the number of live samples. Below 55 units, retain the observation as is.
Otherwise refine the highest peak on eleven slopes with 0.0002 Hz/s
spacing within 0.065 Hz of the peak. Fit the two continuous parameters
with a bounded analytic-gradient optimizer, with requested limits of
12 iterations and 24 function evaluations. Recheck the energy threshold.

To avoid subtracting intermittent pilots, require at least 16 intact
seconds. In at least 70% of the intact one-second blocks the in-phase
projection onto the fitted feed direction must exceed 0.35 in normalized
units. Subtract the least-squares sinusoid on each feed over live samples
only. No iteration or alternate second line is allowed. If nothing passes,
the original packet is unchanged. Fit parameters are local and never
transmitted. Feed identity is computed before subtraction.

At the hub, run the complete parent search as written. Take only the
accepted word, never a backup word. At each station retain one alignment
from its posterior. For PHQ1, integrate the packet waveform at the
selected time, midpoint frequency and slope. Take the mean spectral
power of the feeds at each tone. For PLX2, take the reconstructed
relative log scores after subtracting the row minimum. Cap the entries
of either 63 by 64 matrix at nine. Missing rows are constant.

Let y be the 63 tone labels of the reconstructed data word. Form a
63 by 63 matrix A whose entry at row t and column j is the measured
score for label y[j] at data slot t. Subtract both row and column means,
adding back the grand mean, to obtain D. Define

    z = trace(D) / sqrt(sum of D squared / 62).

Set z to zero for a variance no greater than 1e−12. This is the exact
standardization of the diagonal under a uniform permutation of data
slot indices, including repeated labels. The group statistic uses the
sum of station matrices and the **same** permutation at every station.
Require z at least 5 for the group and at least 1.5 for two or more
stations. The veto can only remove a release. Never add the modulation
test to the original score. A repeated data tone produces identical
columns and is withheld regardless of the pilot. This conservative rule
can also reject genuine messages with little or no variation in their
data symbols. No fixed bit pattern, message class or callsign is used.

The score is conditioned on a word and tracks selected from these
measurements. It is neither a significance test for a full search nor
evidence independent of decoding. Estimate errors with full new trials.

## Measurements and decision plan

Use all seven 11:51 observations on 144 previously unscored 11:51
frequency slices. Their offsets are the ones used by the field study
at 11:58. The underlying receiver files are different. The main-study
frequency slices and the four development channels remain excluded.
Retain the actual recording gaps. These slices come from one epoch
and can share interference. The methods were tried on synthetic input
and development channels before this lock.

| Condition | Count | Signal inserted |
|---|---:|---|
| blank | 144 | None |
| fixed | 96 | Common stationary tone at −47.82 Hz with nominal energy 12 per dwell per feed |
| sweep | 96 | One coherent chirp per radio |
| flutter | 96 | A chirp with additional periodic phase variation |
| clean | 96 | A new random Q65 word at −30 dB with all pilot slots |
| mixed | 96 | Exactly the clean word and channel draws plus the sweep contaminant |
| outage | 96 | One feed, −29.5 dB, no injected pilots, plus a sweeping carrier |

The 96 groups share slice indices across conditions. For half the sweeping
cases the center is uniform from −48.75 to −47.25 Hz. For the other
half it is uniform from −46 to +49 Hz. Draw slope within ±0.0105 Hz/s
and feed energy log-uniformly from 5 to 26 per symbol. Apply additional
per-radio jitter of ±0.12 Hz, ±0.00065 Hz/s and ±15% power. Flutter
adds a periodic phase of amplitude 0.38 to 0.68 cycles with a rate
between 0.038 and 0.082 Hz. The actual receiver noise from each feed
determines the amplitude reference. The Q65 channel generator has
random polarization, independent fading with spectral width 0.10 to
0.27 Hz, ±0.75 dB site variation and a shared small clock error with
receiver jitter. See interference/scene.py for all constants.

A new seed commitment precedes these trials. The evaluator supplies only
anonymous arrays to station workers. Each independent hub invocation sees
seven homogeneous packets and receives no branch label, identity, input
array, level or answer. Byte-identical inputs can share a result. Otherwise
use the same full search for every variant. Each invocation uses exactly
57,344 application bytes. The four-map route has at most four primary
decoder calls per array, with the same extrinsic and ordered passes as
the parent. The waveform route includes every solo, alias, subset,
complement and veto, up to 401 primary calls. No second attempt follows
a rejection. Neither release can promote the other.

Seal all 720 case records before grading, with a checksum of each case.
For each family report outcomes without either protection, with the
order test alone, with subtraction alone and with both. On negative
cases any release is an error. A positive case requires all 77 bits.
Give counts and 95% Wilson intervals, one-sided exact upper bounds for
zero releases and paired 2,000-draw bootstrap differences on the 96
mixed cases. These trials do not establish matched false-alarm rates
for the protected and original methods. They do not test every type of
radio interference. No inference about success on Venus is permitted.
