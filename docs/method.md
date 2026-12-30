# What the hub can recover after a missed lock

## An exact identity behind the field search

At a trial delay, frequency and drift, consider a single data slot.
Write uᵢ(k) for receiver i’s scaled power at tone k, and form the normalized
distribution pᵢ(k) by dividing exp(uᵢ(k)) by its sum over the 64 tones.
The code uses clipped spectral powers as approximate log likelihoods.

For m sites the per-slot agreement statistic is

```text
A = log [ 64^(m−1) × sum over k of product over i of pᵢ(k) ].
```

If all sites except one are uniform, their product contributes exactly
64 raised to the power 1−m. The last distribution sums to one. The result
is zero, regardless of how strong that one site is. This identity also
shows why an erased slot should contain a constant row. Adding such an
observation leaves A unchanged.

Let F(u) be the sum over slots of the log of the mean of exp(u) across tones.
Expanding the normalization above and summing over all 63 slots gives

```text
sum of A = F(sum of uᵢ) − sum of F(uᵢ).
```

With conditionally independent measurements, a common uniform tone in the
numerator and separate uniform tones in the denominator, the expression
has the form of a log likelihood ratio. Here we use it as a **proposal
score**. The clipped powers, calibration, overlap between trial cells,
unknown polarization and possible common interference preclude treating
the optimized value as a calibrated probability.

## Why the radio code helps

The signal has a tone spacing of 1.5 Hz. A shift by one spacing relabels
nearly the whole alphabet. A search based on energy alone can confuse
such shifts even if it estimates fractional frequency precisely. We make
that ambiguity explicit. For each of two peaks in time, drift and
fractional frequency we enumerate all whole-tone aliases inside ±9 Hz.

The field power table is sampled every 0.1875 Hz. This gives eight
interleaved sequences, one per fractional phase of the tone grid.
Every possible 64-tone window has a common interior and two changing
edges. The [implementation](../field/lattice.py) adds the interior and
the two edge sums. It avoids subtracting a very large interference
peak from a nearly equal running total. The independent test in
[test_lattice.py](../tests/test_lattice.py) compares the result with
a direct log-sum over the tones, including a saturated edge.

The nonbinary Q65 constraints distinguish most of the label permutations.
For each proposed word, we reconstruct the full 63 transmitted symbols
and score them against every radio, marginalizing alternative alignments.
A repeated proposal contributes no extra evidence. The search also
considers the leading pilot, a pilot menu, consensus alignments and
solutions suggested by smaller sets of stations.

## Why a checksum is not a discovery

A symbol-wise ordered search can try 13,276 assignments per independent
basis. A twelve-bit checksum and a pad bit reject many assignments, yet
searching millions of them may produce hundreds of valid words in noise.
The check is necessary for protocol correctness. The independent input
controls, score threshold and runner-up separation test address how the
word was selected. Every frequency, time, subgroup and code hypothesis
that can promote a result must be included in controls for that result.

The main receiver calibrated 69 simultaneous searches on whole noise
cases. The field receiver used separate fixed engineering gates, including
a per-station cap, a no-signal component and agreement tests. The trials
report their false releases separately. Searches that use different
numbers of decoder calls cannot establish the isolated effect of a single
message-passing step.

## An exact bound on contamination at a few frequencies

The first interference experiment exposed a problem with a single
coherence model. An interfering carrier whose phase wandered in time
could look like a word with an unusually good order of data tones.
For each radio and the one word that passed every earlier gate, the
field command now asks how much of this evidence depends on just a few
frequencies. These calculations do not feed back into the decoder.

At the selected track of one radio, call the score at time t for tone k
U(t,k). Let y(t) be the tone the decoded word calls for at time t, and
let m(k) be the mean of U(t,k) over all 63 data slots. Associate the
following contribution with each tone.

```text
c(k) = sum of U(t,k) − m(k) over all t for which y(t) = k.
```

Adding up these contributions gives exactly the excess over a uniform
shuffle of the reconstructed tone sequence. Deleting one frequency column
removes its measured score and its permutation expectation. If a tone
occurs five times, all five uses are erased by one deletion.

Deleting a tone with negative c can only improve the excess. If we
remove at most q frequencies, the worst case is to subtract the q
largest positive contributions. Otherwise exchanging a deleted small
contribution for a larger retained one makes the result worse. The same
exchange argument holds separately at every station. One choice of masks
therefore minimizes every individual score and the total simultaneously.
This is why a few sorts replace a combinatorial search over subsets.

The permutation scales are held fixed at their original values. The hub
requires an array score of 5 and two station scores of 1.5, still
satisfied after any three deletions per radio. If the only variation over
time were in three aligned frequency columns at each site, removing
exactly those columns would leave zero excess. Such a case cannot pass.
The same applies to genuine messages with too little variation. This
guarantee concerns the score tables after selecting the tracks and word.
It does not cover arbitrary contamination of the original samples,
rerunning synchronization with missing tones or the risk of another search.

The [receiver](../resilience/evidence.py) uses column sums and sorting.
The [packet audit](../field/audit.py) reconstructs the tone powers with
direct sinusoidal inner products, obtains the scale from pair differences,
and explicitly deletes groups of columns. The [tests](../tests/test_diversity.py)
enumerate all choices at several radios in a small example, including
repeated labels and missing data.

## Related methods

[Quasar](https://swarunkumar.com/papers/quasar-mobicom2021.pdf) combines
distributed weak satellite receptions using terrestrial signals to help
synchronize receivers. [Noels et al.](https://telin.ugent.be/~hs/full/j17.pdf)
develop soft-data-assisted synchronization. [Yue et al.](https://arxiv.org/abs/2309.12828)
use the channel code to estimate multiple satellite offsets.
[Mahin Zaeem et al.](https://doi.org/10.1109/LCOMM.2026.3732808) examine
distributed combining under fronthaul constraints. [Fossorier and Lin](https://doi.org/10.1109/18.412683)
provide the reliability-ordered decoding background.

[Wimmer et al.](https://www.mdpi.com/1424-8220/26/20/6409) demonstrate
blind delay, phase and frequency synchronization followed by combining
in a distributed satellite receiver. Their phase tracking uses correlations
between input branches. In our channel model the complex fades can vary
independently across telescopes. Correlation of complex samples between
sites can then average to zero even when the underlying tone sequence is
identical. For this reason our acquisition step compares the distributions
of tone power. It uses the known Q65 alphabet and slot structure.

[Prior work on erasures under partial-band interference](https://eprints.soton.ac.uk/257051/1/lly-lh-tc-june-2002-1.pdf)
uses reliability tests to select symbols to erase for decoding. Our question
arises after the code search, when the same tone can appear in many unrelated
symbol positions. The worst-case subtraction is an instance of the budgeted
uncertainty studied by [Bertsimas and Sim](https://www.mit.edu/~dbertsim/papers/Robust%20Optimization/The%20price%20of%20Robustness.pdf).
The contribution here is the use of this bound with grouped, repeated tone
labels, a shared permutation scale and independent choices at the radios.

This work tests a one-way receiver for a specific noncoherent waveform.
It has no independent phase beacon and no hub-to-station feedback link.
It revisits synchronization from the original packet and asks the
protocol code to resolve the remaining ambiguity. The paper reports the
conditions in which this design worked, its failures and the limits on
generalizing from this archive.
