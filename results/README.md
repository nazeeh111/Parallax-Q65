# Reading the evidence

The [observation file](archive.json) is the sky result. The original
receiver returned no operational word, so it includes no rejected payloads.
The [calibration file](calibration.json) records both global thresholds,
each estimator’s cut and the empirical maxima used for rank values.

## Start with a question

| Question | File |
|---|---|
| How well did each telescope see the pilots? | [Station results](stations.csv) |
| Were the network transfers the stated size? | [Independent CLI receipts](packets.json) |
| How often did each negative control trigger? | [Controls by method](controls.csv) and [family totals](summary.json) |
| How did the same payloads fare at each signal level? | [Recovery curves](curves.csv) |
| What did an extra kilobyte buy? | [Sensitivity and bandwidth](sensitivity.csv) |
| Does the bandwidth comparison survive other calibration splits? | [Equal average blank rates](calibration-splits.csv) |
| Was a difference distinguishable from noise? | [Paired sensitivity differences](gain.csv) and [paired hit-rate differences](paired.csv) |
| Did the pilotless method work on unfamiliar messages? | [Field trials](field.csv) and [rates](field-summary.json) |
| Did either safeguard help on new interference cases? | [Follow-up comparisons](interference.csv) and [summary](interference-summary.json) |
| Can a few contaminated frequency bins explain the result? | [Frequency trials](diversity.csv) and [summary](diversity-summary.json) |
| What happened at the original sample rate? | [One-radio check](rf.json) and [seven-radio check](fullrate.json) |
| Can I recompute every decision flag? | [Original trial table](trials.csv.gz) and [verification program](../analysis/verify.py) |

The command below needs only a current Python 3 installation. Change the
epoch, byte limit or SNR to view the observed rates. Repeated and
no-Lovell configurations include fewer tested packet types.

```sh
python3 analysis/explore.py --epoch 1158 --max-bytes 4160 --snr -32 --gate matched
python3 analysis/explore.py --epoch 1158 --gate splits --without-lovell
python3 analysis/explore.py --epoch 1151 --snr -30 --subset stress
python3 analysis/explore.py --epoch both --without-lovell
```

### Station coordinates in the recording

`nominal_s` is the predicted time of the first sync slot, in seconds
from sample zero. It includes the offset between the recording and
transmit file, round-trip light time and the leading silence.
`nominal_doppler_hz` is the shift predicted by the geometric model at
that onset, including the small Doppler correction to the audio carrier.
The 1,000 Hz base tone is applied separately. `lag_s` and `residual_hz`
are the station’s leading corrections in seconds and Hz. The latter is
a midpoint correction, and `drift_hz_s` is the residual slope. Positive
lag means a later arrival.

The four hypotheses are in each station’s `hypotheses` array in the
[archive file](archive.json). A local maximum can be produced by noise.
These entries are search proposals. Live counts in [stations.csv](stations.csv)
refer to the leading hypothesis. The `exposure` fields in the JSON are
measured at nominal timing before selecting any correction.
`equivalent` sums the fractions of received dwells, while `intact` counts
only dwells accepted without erasure. Gaps are true missing observations.

## Main study

The 69 estimators share one search family. Case IDs beginning with
`cal` are the 199 calibration pairs. `off` denotes 299 held-out blanks.
`uncoded` and `line` share 32 additional pairs. `inject` denotes 128
pairs, each used at nine strengths. Thus the gzip file contains
118,266 rows, one per estimator per off-channel case. The separate
archive observation brings the total case count to 1,715. A repeated
observation is never counted as an independent trial at a second SNR.

| Method key | Meaning |
|---|---|
| `0/`, `1/`, `both/` | 11:51, 11:58 or the same word across both, UTC |
| `0-omit/`, `1-omit/`, `both-omit/` | As above, with Lovell excluded |
| `solo-*` | Tuned individual raw-input search |
| `average-*` | Power averaging of a single station’s two epochs |
| `fixed` | First local alignment only, 8-bit values |
| `power`, `geometry` | Stacked spectral powers, or summed scores on the nominal track |
| `central` | Full precision complex baseband at the hub with a pooled pilot search |
| `pairN`, `fourN` | Two or four alternative 63 × 64 maps with N bits per element |
| `mean` | Two 8-bit maps with pilot weights, without the code feedback pass |

Only packet estimators have a value in `bytes_per_radio_epoch`. The
centralized reference receives unquantized channelized complex64 arrays,
184,320 bytes per feed before transport metadata. In one complete epoch
this totals 2,396,160 data bytes. The IQ files before channelization
are larger. The primary seven-radio network sends 57,344 bytes total.

### Candidate and operational gates

* `pilot` is the estimator’s raw synchronization score. `detection`
  compares the normalized value against the calibration maximum over
  all 69 searches. It is a separate endpoint.
* `score` is the strongest checksum-valid, independently verified word
  score. The empty list uses −1,000,000,000. The archive uses JSON null.
  `gap` compares the strongest two distinct proposals. It is blank when
  fewer than two distinct proposals were found.
* In the original ledger, `matched` means that the score strictly exceeds
  the second-largest of 199 calibration scores for that estimator.
  Its nominal candidate false-alarm level is 1% under exchangeability.
  In the derived **injection** curves a matched hit additionally requires
  `proposed_exact`, equality of all 77 bits. Matched comparisons do not
  require the operational evidence floor or lead. The measured blank
  rates are reported separately. They can differ across estimators.
* `accepted` adds the 69-search word threshold, 69-unit floor and
  10-unit margin as specified in the [protocol](../protocol/design.md).
  It does not require a pilot trigger. `exact` requires both acceptance
  and exact equality to the hidden word. `wrong` is a release on a
  positive trial with the wrong bits.
* `solo_veto` is defined only for single-epoch `pair8` and `four4`
  decodes, including omissions. Inapplicable entries in the base ledger
  are encoded as zero. The derived curves leave inapplicable
  `network_only` entries blank. A solo at the local acceptance floors,
  a converged verified solo, or a list containing the same word vetoes
  a network-only hit. Only members of the network count.
* `bp_searches` counts distinct primary belief-propagation trials.
  Shorter auxiliary extrinsic sweeps are outside that count. `list_trials`
  counts symbol assignments. `crc_words` counts distinct verified proposals.
  `bp_converged` and `bp_exact` count or flag converged iterative words
  before the final operational decision. `path` identifies the accepted
  route. Blank paths and withheld payloads are intentional.

### Uncertainty

Rate bounds are two-sided 95% Wilson intervals. The summary adds an exact
one-sided 95% binomial upper bound when the count is zero. Sensitivity is
the first 50% recovery crossing of a nondecreasing least-squares fit,
linearly interpolated in dB. A lower crossing is better. Empty cells
indicate a crossing outside the measured range. The `outside` field
gives the direction. The interval covers the central 95% of **finite**
bootstrap crossings. Check `finite_draws` before interpreting it.

The analysis resamples calibration pairs and injection pairs jointly
across all methods and levels 2,000 times. In [gain.csv](gain.csv),
positive is the comparator crossing minus the reference crossing. In
[paired.csv](paired.csv), positive is the reference hit fraction minus
the comparator hit fraction. Both signs favor the reference. The intervals
are descriptive comparisons. The methods have different search costs.
Calibration and validation came from the same two epochs. Exchangeable
frequency slices cannot stand in for additional planets, nights or sites.

### Equal average false alarms across calibration splits

The original protocol matches nominal risk. This additional check averages
over **all** partitions of the 498 ordinary blank pairs into 199 for
calibration and 299 for validation. The receiver scores stay fixed. No
archive file, stress control or injected case enters the calibration pool.
The [results](calibration-splits.csv) are exploratory. They leave the
original holdout counts and the operational gates unchanged.

Each validation blank is tested against 199 other blanks. In any group of
200, two scores exceed the second-highest of the other 199 when each
member takes its turn as the test case. The average is therefore exactly
2/200. We verify two distinct winners exist for every such group for all
69 methods. A tie or too few nonempty lists could break this equality.
An arbitrary deployment need not have a 1% rate.

For each injected case with the right 77 bits in first place, let k be the
number of blank scores at least that high. It passes if the calibration
set includes zero or one of those k. With C(n,r) denoting the number of
subsets of size r from n items, its credit is

```text
[C(498 − k, 199) + k × C(498 − k, 198)] / C(498, 199).
```

Every wrong or absent proposal earns zero. Each `hit_at_` column gives
the mean of these credits over the 128 injected pairs at that level.
Estimate the 50% crossing of the mean curve. A positive
`gain_for_reference_db` favors four 4-bit maps in the same array.
We resample whole blank and injection pairs in parallel across all
receivers 2,000 times. Each draw recomputes the split average. Intervals
use the same finite-crossing convention as the main study.

The [independent verifier](../analysis/verify.py) uses a different count.
If the second-highest calibration score has descending rank r among all
498, the calibration set includes one higher and 197 lower scores.
There are (r − 1) × C(498 − r, 197) such sets. The validation count is
then r − 2. Its 2.5th and 97.5th percentiles across splits are 0 and 10
out of 299. This explains how apparently different blank rates can arise
from a common rule. These overlapping splits supply no new recordings.

## Field study

The second [protocol](../protocol/field.md) fixes a separate waveform
format and a larger search. Its 784 decisions comprise 144 unmodified
noise windows plus ten paired conditions at the first 64 of these same
slices. The bands are disjoint from the main study. The unit is the noise
slice, and rows sharing a pair ID are not independent observations.

`released` counts every common payload emitted by the hub. On noise,
valid pilots with uncoded data, a split array or unrelated words, every
release is scored as a failure. On other scenes, `exact` requires all
77 target bits. The first, local, guided, shared and lattice columns
record separate diagnostic routes. Their gates and computation differ.

The strict endpoint vetoes both full-precision and compressed solos.
`first_near`, `hints_near` and `menu_near` count stations with at least
one alignment within 1/3 s and 0.6 Hz of the injected track. The first
uses only the first transmitted hint, the second uses all six, and the
third uses the hub's local pilot choices. `selected_outside` counts exact
track triples outside that latter menu, including a change in drift.
The unassisted data search still uses the known frame structure and the
coarse passband. `omit_same` counts reduced-array attempts confirming
the accepted bits. Overlapping subarrays do not constitute independent
replications.

## Follow-up on persistent carriers

The original receiver failed on all 32 line-only cases. Its individual
decisions are preserved in `trials.csv.gz`. Among 2,208 correlated method
evaluations of those cases, the [case audit](audit.json) found 1,569
operational releases. In all 1,569 the re-encoded data occupied a single
distinct tone. A match to a valid error-correcting code is insufficient
protection against this type of interference.

The [third protocol](../protocol/interference.md) was frozen after
identifying that failure and before scoring its own 720 cases. It uses
the same offset list as the second protocol with the **other epoch’s**
noise, including the 11:51 gaps. The 144 unmodified cases and six
conditions on 96 of those same slices are paired across variants.
They are different conditions, not 720 independent observing epochs.

There are four rows for each case in [interference.csv](interference.csv).
`phase` and `maps` are the unaltered waveform and four-map routes.
The corresponding `filtered_` rows use station-side projection of a
persistent coherent signal before encoding. Each row contains results
before and after a time-order check. The check can only remove a candidate.
No waveform and likelihood packet enter the same inference.

| Summary variant | CSV method | Decision column |
|---|---|---|
| `plain` | Unfiltered | `initial` |
| `order` | Unfiltered | `released` |
| `filter` | Filtered | `initial` |
| `both` | Filtered | `released` |

The matching columns are `initial_exact` and `exact`. `incorrect`
counts a final release that does not match the known positive word,
including any final release on a negative case. `agreement` is the
conditional permutation contrast at the selected track. `support`
counts radios at or above 1.5. These values are blank if there was no
candidate. `removed` is the number of radio streams that underwent
coherent subtraction in the filtered experiment. `transfer_receipt`
is the digest of the seven frames presented to that hub invocation. When
two methods produce identical input the result is reused. The
`word_receipt` is a fingerprint of the pre-veto candidate on a
positive trial only. The separate checker recomputes its match against
the new randomization seed.

The `paired_gain` in [the follow-up summary](interference-summary.json)
gives the absolute difference in exact recovery rate after both
safeguards versus neither. Divide percentage-point gains by 100 to compare
them with these fractions. A zero-width paired interval can occur when
every paired difference agrees. Use the rates and intervals for each
individual condition as well. This follow-up has its own false-release
measurements and does not change the main bandwidth study.

### What the filters did

In the 96 mixed waveform trials, the original field route released
32 exact and 52 incorrect words. The order veto alone removed all
52 errors, leaving 32 exact. Station subtraction recovered all 96.
The paired gain with both safeguards was 66.7 percentage points
(95% interval 57.3 to 76.0). The waveform receiver also recovered
96/96 with missing pilots and a sweeping carrier. The two conditions
share noise and labels. Clean cases had 96/96 exact waveform recoveries
with or without the safeguards.

Both packet formats withheld every fixed and steadily sweeping line
with the two safeguards. Phase-modulated interference still produced
false words in 4/96 waveform tests (95% interval 1.6–10.2%) and
2/96 map tests (0.6–7.3%). One case occurred in both groups. Those
five distinct failures motivated the fourth experiment.

## Frequency diversity in previously unscored time windows

The [fourth protocol](../protocol/diversity.md) uses seconds 125 through
245 of the recordings. The earlier tests used samples near the echo
arrival at 282.5 seconds. The new 299 frequency groups are spaced by
at least 384 Hz. Even indices use the first epoch and odd indices the
second. This is a different time sample from the same recording campaign.

The [trial ledger](diversity.csv) has four rows per case, one per format
and station processing choice. Each row contains two hub verdicts.
The final field commands use the `both` variant.

| Summary key | Station processing | Hub verdict in the trial ledger |
|---|---|---|
| `parent` | Coherent subtraction | `candidate`, already through the original order veto |
| `veto` | Coherent subtraction | `released`, also through the deletion test |
| `notch` | Coherent subtraction plus up to two moving notches | `candidate` |
| `both` | Coherent subtraction plus moving notches | `released` |

`candidate_exact` and `exact` require equality of all 77 bits before
and after the new veto respectively. The conditional array score
`agreement` is the worst remaining order score with three deleted tone
frequencies per radio. The statistic `support` counts stations that
still score at least 1.5. The `radius` is the largest budget passing
both the array and individual thresholds. All three fields are blank
when the parent method withheld the word.

For every positive case the strict veto checks all participating raw
and compressed single-site searches, including the other packet format.
The raw comparison also runs on controls with indices below 64.
`raw_comparisons` counts radios, `raw_calls` counts primary decoder
calls and `raw_assignments` counts enumerated symbol assignments.
`packet_solo`, `packet_converged` and `packet_listed` report the
compressed comparisons within that row. `veto` covers the union of the
raw and packet comparisons, even if the solo accepted a different word.
It can only withhold the strict designation.

In the [summary](diversity-summary.json), `either` counts any release by
at least one final format in that case. This is a joint stress diagnostic.
Each actual invocation receives one format. `notches` counts filtered
tracks across all stations in that condition. Up to two can be removed per
radio. Paired changes compare final and parent **exact** recoveries, with
the same frequency slice and message as the unit of resampling. A correct
positive must match the freshly randomized 77-bit target. Split and
uncoded cases have no target and any release is an error.

### Why exact and strict counts differ

A radio that accepted or converged on a checksum-valid **different**
word also vetoes a strict network-only claim. We kept that rule after
measuring its effect. The table partitions the final waveform receiver’s
correct recoveries, counting one event only once across the solo searches.

| Condition | Exact | Target in a solo list | Other solo veto, target absent | Strict |
|---|---:|---:|---:|---:|
| Clean, 64 | 64 | 1 | 7 | 56 |
| Mixed, 64 | 64 | 1 | 34 | 29 |
| Outage, 64 | 62 | 0 | 32 | 30 |
| Dual, 32 | 32 | 30 | 2 | 0 |

This breakdown is descriptive and was computed after scoring. For
each exact `notched_phase` row, take the union of the target-list flags
on all four rows of the same case. If any list contains the target,
count it in the first exclusion column. Otherwise a positive `veto`
goes in the next column. The remaining count is the predeclared strict
outcome. See [the calculation](../analysis/diagnosis.py).

In mixed cases the strict counts were 3/32 in the 11:51 file group and
26/32 in the 11:58 group. The generator tied carrier placement to
the same even or odd index used for the recording epoch. All first-group
interferers were near the synchronization frequency, while second-group
frequencies spanned the data band. **Epoch and carrier placement are
confounded.** These data cannot isolate either effect.

The final waveform receiver released no common word in any negative
condition. The map receiver released 13/32 on the split controls
(95% Wilson interval 25.5–57.7%). Counting a release from either format
also gives 13/32. The two formats are separate experiments. Only the
waveform format has the majority and competing-subgroup checks.

## Integrity and provenance

[Source manifest](../protocol/freeze.json) ·
[Main seed commitment](../protocol/commitment.json) ·
[Main record hashes](sealed.json) · [Main reveal](reveal.json) ·
[Field commitment](../protocol/field.json) ·
[Field record hashes](field-sealed.json) · [Field reveal](field-reveal.json) ·
[Runtime](runtime.json) · [Follow-up commitment](../protocol/interference.json) ·
[Follow-up records](interference-sealed.json) · [Follow-up reveal](interference-reveal.json) ·
[Frequency commitment](../protocol/diversity.json) ·
[Frequency records](diversity-sealed.json) · [Frequency reveal](diversity-reveal.json)

These local commitments include public randomization data for reproducing
the tests. They are not credentials. The unfiltered trial records, receiver
IQ, individual packets and private evaluator workspaces are not distributed.
An [optional case audit](../analysis/audit_cases.py) checks the private
records after an independent replay. See the [reproduction guide](../docs/reproduce.md)
and [observer credits and license](../NOTICE.md).

### Check the injected words without listening again

The [main certificates](certificates.json.gz) and
[field certificates](field-certificates.json.gz) contain one set of
receipts per positive test. Each receipt hashes the 13 information
symbols after padding, both check symbols and the 63 re-encoded symbols,
in that order, using one byte per six-bit value. The operator computed
the receipts from accepted results with the upstream C encoder.

```sh
.venv/bin/python -B -m analysis.certificates
.venv/bin/python -B -m analysis.recheck
```

The first command checks the first two studies. The second covers all
four and rebuilds the numerical tables. Each regenerates the hidden
messages from the post-seal seeds and uses a separate polynomial
implementation, the transposed encoding matrix and the released receipt
hashes. The checkers need NumPy and run without importing the decoder.
They check the positive-trial acceptance and exact-match flags. Establishing
what a station observed requires a replay or a new independent test.
