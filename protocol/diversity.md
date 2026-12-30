# Frequency diversity under drifting interference

This follow-up was designed after the [interference study](interference.md).
The earlier waveform receiver released four false words on 96 periodically
phase-modulated carriers. The map receiver released two. Those results
remain in the record. The five distinct failed cases and wholly synthetic
signals were used for engineering. They are ineligible as validation.
This test uses new receiver time windows. It does not revisit any target
observation. Its local commitment is separate from the first three.

## Primary questions

1. On the 299 single-interferer flutter trials, how often does the final
   waveform receiver release any word? Repeat this measurement on the
   same 299 unmodified blank sets.
2. On the 64 mixed cases with all pilots, how much does exact waveform
   recovery change when adding the two safeguards to the preceding
   receiver? The signal is −32 dB per station relative to 2,500 Hz.
3. How many of those mixed recoveries survive the strict solo veto?
   A wrong standalone word also vetoes a network-only designation.

Report all four variants on both wire formats in every condition, including
clean losses, wrong words and refusals. A change in a decision rule has no
retroactive effect on any earlier result. New rates are engineering
measurements on this noise sample. They are not deployment guarantees or a
matched-risk comparison with the first study.

## A bounded station operation

The parent station fits at most one phase-coherent chirp. After that fit,
each additional pass searches for energy persisting along a narrow
frequency track even when the phase is unpredictable. Use normalized,
whitened feeds and the common exposure mask. For every intact second,
compute an eightfold zero-padded spectrum. Average the per-feed powers
normalized by the 192 samples in a second.

Evaluate 961 midpoint frequencies at eighth-Hz spacing from −60 through
+60 Hz and 17 slopes from −0.016 through +0.016 Hz/s in 0.002 Hz/s steps.
Round each second's midpoint shift to the closest bin. Rank the 16,337
tracks by mean power clipped at five. At least 24 intact seconds are
needed. Only the first-ranked track may pass. At least 62% of the intact
seconds must have power at least 1.65 on that track.

Dechirp each uninterrupted span of at least two seconds independently.
Take its Fourier transform. Zero components within 0.65 Hz of the track,
then use a squared sine transition to unity at 1.05 Hz. Restore phase.
Skip shorter spans and preserve every original gap. Repeat the search
once only if the first track passed. Stop after at most two notches.
No payload, time slot or pilot location is used to find the tracks.
All fitted parameters stay local. A notch can remove genuine evidence.

## What the frequency certificate guarantees

The hub executes the complete parent search and its order check, once.
On its accepted word only, use the same clipped data scores, timing,
alignment, frequency and drift as the order check. There are n = 63 data
slots and 64 possible tone labels. Write y[t] for the reconstructed label
and U[i,t,k] for the measurement of tone k at radio i in slot t.

For each radio and label compute

```text
c[i,k] = sum over t with y[t] = k of (U[i,t,k] − mean over s of U[i,s,k]).
```

Summing c gives the original order excess. Removing all measurements
of a label sets its contribution to zero, including its expectation under
a random permutation. Its repetitions leave together. With a budget of
q tone labels **per radio**, the smallest remaining excess is the sum of
all contributions minus the q largest positive contributions at each
radio. This is exact since the choices at different radios are independent.
The adversary can erase different frequencies at every site.

Divide each remaining excess by its original permutation standard
deviation. The array scale includes cross terms from the common
permutation. Keep these scales fixed across deletions. A degenerate
scale gives score zero. A word passes for q = 3 only if the worst array
score is at least 5 and the worst individual scores reach 1.5 for two or
more stations. Three labels allow a line and two neighboring tones or
three arbitrary frequencies. Also report the largest q passing both tests.

If all time variation were confined to three aligned tone bins at each
station, the worst remaining excess would be at most zero, regardless of
the proposed word. This is a deterministic statement about the selected
score tables. It does not bound radio interference spread across many
tones. It does not certify a new decode from altered samples or give a
false-alarm probability. Even a genuine low-diversity word can be lost.
No message syntax, known bits, histogram threshold or template is used.
The test never increases the word score, reopens search or substitutes
a runner-up.

## Time-disjoint observations

Use the original 26 eligible receiver files, verifying their hashes and
numeric headers. The additional windows run from seconds 125 to 245 from
sample zero. Filter context extends 0.125 s on either side. This follows
the initial transmission interval and precedes the earliest expected echo
and the UK recording gaps. We examined only gross ADC levels and gap
metadata when choosing a time window. Seconds 12 to 132 had atypically
large amplitudes at one receiver and were excluded.

Use zero coarse motion and an artificial nominal onset at second 128.
Select 299 receiver offsets from two regions of baseband, starting at
−97,000 Hz and +44,000 Hz and ending before −14,500 and +95,000 Hz
respectively. Step by 384 Hz and use the fixed permutation in
`resilience/bank.py`. Even indices use 11:51 UTC, odd indices 11:58.
Each observation is independent of the earlier tests in sample support
only. Hardware, interference, day and site are shared. Receiver noise
can be correlated. No transmitter file, station description or observed
payload enters a decoder.

## Hidden signals and controls

| Condition | Count | Content |
|---|---:|---|
| blank | 299 | Unchanged noise |
| flutter | 299 | One periodically phase-modulated moving line |
| clean | 64 | Standard random Q65 word at −32 dB with all pilots |
| mixed | 64 | Identical to clean with that slice's flutter added |
| outage | 64 | Same mixture with the injected pilots removed |
| twin | 32 | Two modulated narrow signals |
| wander | 32 | Interrupted line with irregular frequency walk |
| dual | 32 | All available feeds, −29 dB signal and two lines |
| split | 32 | Four and three radios receive different −24 dB words |
| uncoded | 32 | Common pilots with random independent uncoded tones, −26 dB |

Conditions reuse the first indicated number of slice indices. Use the
first feed except for dual. Draw one new uniform 77-bit word per positive
index. Use the upstream encoder and the inherited fading simulator.
Draw shared delays within ±0.54 s, carrier within ±1.8 Hz and slopes
within ±0.0045 Hz/s. Per-radio errors are within ±0.08 s, ±0.12 Hz and
±0.00085 Hz/s. Vary station power by ±0.75 dB. Draw the narrow fading
width between 0.10 and 0.22 Hz. Keep noise in every missing pilot slot.

The first line follows the parent flutter model. Half the midpoints are
near sync and the rest span the data band. The second, if any, is
27.75 Hz away with separate phase, strength and slope. The wander model
uses frequency knots every ten seconds, uniform deviations within
±1.2 Hz and an 80% chance of activity per ten-second span. All constants
and random streams are fixed in the signal generator.

## Exact search and validation budget

Process all 950 cases. Compare the coherent station fit and the extended
fit, each with and without the extra hub veto. In each case run the
8,192-byte PHQ1 waveform and four-map PLX2 paths separately. Each hub
invocation receives seven packets, 57,344 application bytes. Identical
packet sets may reuse one search. Never combine the two encodings of
one observation. Use every parent pilot, data alias, subset, complement
and code proposal. Per arm the limits remain 401 primary calls and
402 ordered bases for PHQ1, four of each for PLX2. The inherited
auxiliary extrinsic passes stay unchanged.

The separate solo comparison cannot promote a hub decision. Test every
individual four-map packet as well as the built-in PHQ1 solos on both
station versions. For indices 0 through 63, covering every positive
case, also run both the tuned original single-dish receiver and the
full-precision pilot-plus-data solo on original and finally cleaned
arrays. Skip identical versions. This costs at most 14 × (11 + 32)
primary calls plus at most 14 × (7 + 32) ordered bases for the raw
comparisons, and 28 primary calls and bases per map arm for packet solos.
Veto a strict designation for **any** accepted solo, converged verified
solo or appearance of the target in any solo list across these arms.
Any common release on a negative case is a failure.

Commit the numerical sources, protocols and digest of a new 32-byte
seed locally before scoring. Station workers receive only anonymous
blocks and a boolean scheduling the extra solo comparison. Hub workers
receive only packets. Randomize job order independently of the secret.
On resume verify sources, runtime, noise banks and every completed
record. Seal all 950 cases before revealing the seed and grading.
Verify checksums, encoders, receipt digests and all 77 bits. Publish
aggregate results and four rows per case. No rejected word is released.

Give 95% Wilson intervals and exact one-sided upper bounds for zero
events. Compute paired changes by resampling whole slice indices 2,000
times, using the same draw across methods within each condition. Reuse
of a slice, packet or word never increases the denominator. These
intervals assume exchangeable slices in the indicated conditions.
