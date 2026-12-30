# A second experiment on unknown data tones

This supplement tests a new acquisition method on disjoint receiver noise.
It never searches the Venus carrier. The analysis plan and study in
[design.md](design.md) stand on their own. The main archive decision was
available when this supplement was finalized. This is a local commitment
before scoring the **field trials**, without an independent challenge owner.

## Question and limits

Can a hub recover an unfamiliar 77-bit message when the entire synchronization
carrier is absent, under one 8,192-byte transmission per receiver? The primary
field endpoint is the strict network-only rate on the 64 **pilotless** cases
at −30 dB. A hit requires an exact operational decode at the hub. Veto it if
any radio accepts any word, if any individual sum-product decoder converges to
a verified word, or if the target appears anywhere in a single-radio verified
list. Apply this veto to all seven full-precision searches and all seven
searches on packets. Report the raw exact fraction separately.

This is a stress test of the engineering idea. It uses simulated transmissions
and real background IQ. It does not establish what the observatories could
decode on the sky. The propagation model has independent fading between sites,
a common track with bounded jitter except in one stress condition, and no
light-time dispersion. The regular symbol clock, modulation, nominal window
and approximate receive band are known. User-provided nominal timing and
frequency must never be derived from a known payload.

## Station and hub

The transmitted record is 272 bytes of header and 7,920 bytes of resampled
complex data. The 120 s stream has 132 samples per second and four bits per
sample across all feeds. One channel uses two bits per quadrature. Two
channels use one sign bit per quadrature unless the leading pilot supports
a polarized beam with compatible data energy. In that case quantize the one
projection. Record a 960-bit time mask and six local hints. Attach no labels,
station names or side information. Hash the original feeds to detect repeated
observations. Reject corruption or mixed event labels.

A station scans 25 start lags, 5 slopes and 97 frequency cells at intervals
of 1/6 s, 0.1875/28 Hz/s and 0.1875 Hz respectively. The widest search has
12,125 cells. Pilot acquisition uses the principal polarization when available.
Use the first local choice, six local modes and a six-mode proposal guided by
peer pilot maps. Exclude the receiving station from its own peer map. Drop the
strongest peer at each location when at least three peers remain. Try up to
six extra joint alignments from three consensus peaks.

A second acquisition route uses the 63 data slots and a uniform unknown
tone at each slot. At one timing, slope and frequency, let u be the table of
clipped, scaled spectral powers of a station. Let F(u) be the sum over slots
of the log of the mean of exp(u) over all 64 tones. Seek peaks of

    F(sum of station tables) − sum of F(individual station tables).

This measures agreement on the same unknown tones versus independent tones.
It provides proposals only. Moving the carrier by 1.5 Hz merely shifts most
of the label alphabet by one. Suppress neighbouring fractional peaks across
those aliases, retain two peak families and test every in-range integer shift,
at most 26 proposals. A single radio instead maximizes F(u) and tries the
same two peak families in addition to its six pilot hypotheses. Recompute
one independent data peak family and guided pilot fit after omitting each
radio. An additional search on the complement of the leading support group
checks for a hidden second word. The reduced searches may propose words.
They receive no additional votes.

Every proposal is subject to the inherited pad, CRC and independent encoder
tests. The ordered search uses at most 13,276 assignments per basis with
the same order, radix and retention as the main study. The first fixed
alignment uses one decoder call. Local and guided combinations have at most
four per route plus cavity and extrinsic passes as in the main design.
The extra six alignments have at most six calls and bases. The data routes
have one per alias. Each solo has at most 32 calls and bases with 40 iterations.
All other main calls have 32 iterations. Reduced arrays have up to four guided
calls and 13 data calls. For seven radios the hub uses at most 401 primary
decoder calls, including the one optional complement. Auxiliary extrinsic
passes are accounted separately by algorithm. No test is stopped early on
success. Record actual deduplicated searches and assignments.

Deduplicate coincident alignments. For the final score, assign weights using
only bounded pilot evidence, with zero log weight for data-only alignments.
Compute each radio's log evidence L by marginalizing its whole-word
likelihood ratio over the alternatives. Its single contribution is

    min(43, log(0.18 + 0.82 exp(L))).

The constant term models a radio that carries no information about this
word. Require a score of at least 69, a gap of at least 10 if a runner-up
exists, and a strict majority contributing at least 3. Reject sufficiently
supported competing words with at least two exclusive supporters on
each side. Tolerate only one contrary solo and only if at least two thirds
support the winner and removing that radio confirms it. See array.py for
the exact rule. Scores are heuristic and subject to selection. The label
scramble diagnostic on radio omissions is descriptive only.

## Blind trials

Use 144 additional 11:58 UTC slices, separated by at least 204 Hz from
one another and 200 Hz from main-study slices. The channelizer and raw
input checks are unchanged. The first 64 supply the paired scenes below.
Reuse the same hidden uniform 77 bits in the positive scenarios of a pair.
Shuffle station order and draw independent channel realizations per scenario
except for the paired two-level pilot outage. Injections use the reference
C encoder before synchronization, independent polarization, a Gaussian
spectrum of standard deviation 0.095 to 0.245 Hz plus the inherited broad
component, and ±0.75 dB per-station variation. SNR is referenced to 2,500 Hz
during active data slots. The residual epoch offset is uniform within
±1.48 s, ±7.7 Hz and ±0.0095 Hz/s with individual uniform errors within
±0.083 s, ±0.145 Hz and ±0.0012 Hz/s.

| Scene | Cases | Input |
|---|---:|---|
| noise | 144 | Unmodified seven-radio noise |
| pilotless | 64 | First feed only, −30 dB, no injected signal in any pilot slot |
| faint | 64 | Identical draws at −32 dB |
| dual | 64 | All available feeds, −29 dB, all pilots absent |
| decoy | 64 | One feed at −30 dB, true carrier within ±3.7 Hz plus jitter, a distinct −22.5 dB pilot train with no data per radio |
| wide | 64 | All feeds, −30 dB, three separate 24 s outages |
| independent | 64 | All feeds, −29 dB, independent offsets within ±1.6 s, ±8 Hz and ±0.011 Hz/s |
| outlier | 64 | Six radios at −29 dB and one unrelated word at −22 dB |
| split | 64 | Four at −25 dB and three at −22 dB on different words |
| uncoded | 64 | Common valid pilots and independent random data tones, −27 dB |
| unrelated | 64 | Seven different valid transmissions at −25 dB |

For the four negative scenarios, including split, count **any** release as a
failure. A correct majority in outlier is scored separately. A release on
any of the other positive scenarios must match all bits. Count new alignments
and the presence of a true peak within 1/3 s and 0.6 Hz after grading. This
tolerance serves only to describe search failures and does not affect recovery.

Two independent process pools receive anonymous arrays at the stations and
only the seven packet byte strings at the hub. The local evaluator creates
the payloads from a fresh 32-byte random seed committed by SHA-256 before
the first trial. Verify the source, environment, inputs and all existing
records on resumption. Seal all 784 results before releasing the test seed or
grading. Publish the per-case verdict, comparison hits and proposed search
cost without any rejected bits.

Report 95% Wilson intervals for individual rates, exact one-sided 95% upper
bounds for zero events, and paired bootstrap differences on identical slice
indices for comparisons. Keep each negative scenario separate. These gates
are fixed engineering choices. No matched false-alarm claim across field
routes is planned. The main study supplies the matched bandwidth curves.
