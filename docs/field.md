# Listen to one unfamiliar event

Seven radios can disagree about the start, drift or carrier. Choosing a
single peak early discards every other possible alignment. The field mode
sends enough of the narrowband waveform for the hub to revisit all three
parameters. Each radio contributes one 8 KiB packet, even with two feeds.

This is a research receiver for Q65-120B. It requires an approximate window
and tuning model. It does not identify a transmitter or prove that a decoded
message came from a particular direction. The separate [Venus replay](reproduce.md)
uses its own frozen likelihood packets and decision rules.

## A working example

From the repository root, run

```sh
./listen
```

The command makes seven simulated captures of a random message. The signal
is absent throughout all 22 pilot slots. The output includes a readout, a
self-contained HTML report, a JSON decision and seven transferable packets.
The default demo uses a reproducible seed. In a demo the generator checks
the bits only after the hub returns its decision. No real data download is
needed.

| Try | What to inspect |
|---|---|
| `./listen demo pilotless --seed 160` | Compare the seven first peaks with the alignments selected for the word. Check all 77 bits. |
| `./listen demo carrier` | A persistent carrier with no data should be withheld. |
| `./listen demo jammed` | A separate drifting carrier competes with a pilotless word. |
| `./listen demo crowded` | Two independent moving carriers change phase while all the pilots are missing. |
| `./listen demo flutter` | Keep the same noise and interfering carriers as crowded. Remove the injected message. |
| `./listen demo diversion` | Each radio receives a stronger, unrelated pilot train. |
| `./listen demo joint` | A missing interval erases whole data slots. |
| `./listen demo outlier` | One loud radio carries another valid word. Inspect its negative evidence. |
| `./listen demo split` | Two subarrays carry different words. The decision should withhold a common payload. |
| `./listen demo noise` | Look at the number of checksum-valid proposals that do not pass the evidence gates. |

The `crowded` and `flutter` demos use the same background noise and two
interfering waveforms for a given seed. The first has a simulated pilotless
word and the second leaves that word out. Neither example contributes to
the blind results.

Use `-o new-directory` to choose the output. Each output directory must be
new or empty. A different seed can give a different result. A miss is a
completed measurement. Malformed data, mixed observations and broken
checksums stop the command with a nonzero exit code.

## Recordings in one folder

Place the local SigMF pairs for **one** event in one directory. Give each
station a distinct stem. A single file pair may contain one feed or two
interleaved feeds. Alternatively use `station.chan0.sigmf-meta` and
`station.chan1.sigmf-meta` with the corresponding data files. Both feeds
must have the same duration, tuning and time origin. Files in subdirectories
are ignored. Radio numbers follow sorted metadata filenames. When combining
packets directly, radio numbers follow command line order.

If the streams already have the expected sync carrier at −48 Hz and the
first pilot starts around second 3, use the defaults.

```sh
./listen check captures
./listen run captures -o observation
```

For different start times and center frequencies, give the predicted
**received** time of the first slot and the **received** sync frequency.
The values below illustrate the command interface only.

```sh
./listen check captures --arrival 2026-08-01T11:20:03Z --carrier-hz 1296001000
./listen run captures --arrival 2026-08-01T11:20:03Z --carrier-hz 1296001000 -o observation
```

UTC arrival is converted with each file's `core:datetime`. The carrier is
converted with `core:frequency`. Omit either option to use a relative value
instead. `--start` gives seconds from the first sample and `--tone-hz` gives
the sync carrier above complex baseband zero. Inverted spectra require
`--invert`. Supply the frequency model for the signal **after** conjugation.

## Dishes at different locations

Each observer can make a packet on an ordinary computer. Use one shared
opaque event label for the transmission and different labels for different
events. The label is compared through a digest. Keep it independent of
the message. A station can apply its own predicted drift and curvature.

```sh
./listen pack east.sigmf-meta --event pass-27 --start 4.2 --tone-hz 1000 \
    --drift -0.021 --curvature 0.00001 -o east.phq
./listen pack west.chan0.sigmf-meta west.chan1.sigmf-meta \
    --event pass-27 --start 3.1 --tone-hz 993 -o west.phq
./listen join east.phq west.phq -o joint-decision
```

Exchange only the `.phq` files via your own transport. No service,
registration or Internet access is needed after setup. A receipt allows
a local observer to identify their packet in the decision. The application
checks exact duplicate feed fingerprints, a common event digest and CRC-32.
These checks catch accidents. They cannot authenticate a station, detect
all recodings of the same data, or guarantee statistically independent
noise. Keep raw captures, packet receipts and decoded traffic private
unless you have permission to share them.

## Check a result independently

To check the result of `run` or `demo`, keep `decision.json` and the
`packets` subdirectory together. No input recordings or report HTML are
needed. Give the output directory to the audit command.

```sh
./listen audit observation
```

For a `join` result, list the original packets in the **same order**
as the hub received them.

```sh
./listen audit joint-decision east.phq west.phq
```

The audit verifies the four study source locks and runs the packet-only
decoder without loading the claimed result. On a release it checks the
inferred checksum, every re-encoded symbol, the station contributions and
the tone-order veto. For waveform packets it correlates the selected
samples directly with sinusoids. For maps it recomputes the likelihood
mixture in double precision. It checks the order statistic from pairwise
exchanges of data slots. For the waveform view it then checks all 65
settings of the frequency-loss slider by deleting actual columns. For
the maps it verifies the required budget and both sides of the reported
boundary. These checks cannot propose a new payload.

Only then does it open the JSON and compare all receiver fields, including
packet fingerprints, the number of attempts, station evidence and any
abstention. It prints the first differing field on failure. The comparison
is exact, so even a small platform-dependent rounding change can require
investigation. Demo labels and the generator's answer comparison are
outside the audit. The printed SHA-256 identifies the decision file.

This is a reproducibility check. The search and packet readers are shared
with the receiver. The audit cannot verify what a radio observed before
compression, identify a physical sender, certify an unmodified deployment
or establish how many earlier attempts an operator made.

## Which radios were essential?

After a full-array waveform recovery, check **all** groups of two through
seven radios. For an output from `./listen run` or `./listen demo`, use

```sh
./listen subsets observation --jobs 4
```

For a previous `join` decision, supply the original packets in the same
order. Use a fresh output directory for each run.

```sh
./listen subsets joint-decision east.phq west.phq -o comparison
```

The command audits the full result before trying any smaller groups. A
failed audit or a withheld word stops the comparison. The default is two
CPU workers. There are 119 extra hub runs for a seven-radio array. The
input limit is seven because the work roughly doubles per additional
radio. The normal receiver still supports up to 16.

Open the printed `subsets.html` file to toggle stations. **Smallest match**
shows one of the fewest-radio groups that reproduced the word. **Closest
failure** finds a group that lost the word while keeping as many radios
as possible. **Swap one radio** keeps bandwidth fixed and prefers a change
of outcome when possible. **Try a reversal** appears if adding a radio
turns a match into a refusal. Radio numbers use the original packet order.

The output is descriptive. Never use a subgroup to rescue a refusal or
inflate a detection count. For an example with a known injection, see
[the seven-radio experiment](experiment.md).

## Interference safeguards

A continuous signal can mimic a valid Q65 codeword at a shifted carrier.
The original study failed that test. The shipping field receiver now
fits and subtracts at most one persistent coherent carrier at each station
before encoding. It checks persistence over the live recording to protect
brief pilots. The station then looks for narrow tracks of persistent power,
including signals whose phase wanders. It can remove up to two more
tracks by filtering narrow bands around them. Each section between gaps
is filtered separately. The local command prints a notice if a filter ran.
No fitted parameters are sent to the coordinator.

After decoding, the hub asks whether the observed *order* of the tones
matters. It compares the chosen order with every permutation in aggregate,
holding fixed the counts of each tone. The exact variance under shuffling
is available without enumeration. Two radios must each score at least
1.5, with a combined score of at least 5. These are veto thresholds.
The receiver never searches for a replacement word after a veto. Read
[the follow-up design](../protocol/interference.md) for the assumptions
and limits. Genuine data with too little tone variation can also be
withheld. A score cannot establish a source or a probability of correctness.

### How much can the result lose?

Open **How many tones can the evidence lose?** in the waveform report.
The slider starts at three. At this setting the test discards measurements
at the three most helpful tone frequencies at each radio. The discarded
frequencies can differ between sites. All occurrences of one tone leave
together. A recovery must still pass the order check.

**First failure** moves to the smallest number of removals for which
some choice of frequencies can break the check. Select a radio to trace
its individual score. **Reset to 3** returns to the setting used at
reception. The full response is stored in `frequency_loss`. The
`diversity.radius` field records the largest passing budget.

The bound covers every possible choice of that many frequencies on
the selected tracks. It holds the decoded word, timing, scale and all
other choices fixed. The slider never chooses another word or alters
the decision. Interference that spreads over more frequencies can still
fool the receiver. See the [proof](method.md) and the
[time-disjoint experiment](../protocol/diversity.md).

### Prefer likelihood tables?

Use `./listen run captures --format maps -o mapped` for four 4-bit maps.
The same interference checks apply. This route needs tighter residual
timing and frequency than the waveform route, roughly ±0.83 s and ±2.25 Hz.
The hub has no waveform to revisit after the station makes those four
choices. It produces per-radio evidence in JSON. The interactive report,
split-group checks and leave-one-out diagnostics are specific to the
default waveform format.

**Map mode has a measured conflict failure.** It released a word on
13 of 32 cases with two different valid transmissions across the radios.
The waveform receiver withheld every one of those 32 cases. When
multiple transmitters, overlapping recordings or an uncertain event
label are plausible, keep the default waveform path. Neither format
can establish which physical source produced a word.

For separate sites, use the following command with the appropriate tracking arguments.

```sh
./listen pack radio.sigmf-meta --format maps -o radio.plx
```

Combine with
`./listen join reports/*.plx -o decision`. PLX2 carries no event label.
Keep just one event in the folder and do not pass `--event`. The field
command accepts the four-map, four-bit layout. If you give it existing
packets it can check tone order, but it cannot subtract a carrier from
samples it never received.

## Acquisition envelope

* The hub accepts 2 to 16 distinct stations. The controlled field study
  measures **seven**. Performance at other array sizes is uncalibrated.
* Use contiguous [SigMF](https://sigmf.org/) recordings with one capture
  starting at sample 0. Supported types are complex signed 8-bit,
  unsigned 8-bit, signed 16- and 32-bit, and floating 32- and 64-bit.
  Multibyte samples take `_le` or `_be`. Use a whole rate from 160 to
  2,000,000 complex samples/s. The format adapter rejects external datasets,
  extra header or trailing bytes and multiple tuning segments.
* Provide at least 3 seconds of context before onset and 117 seconds
  after it when possible. Partial coverage is permitted. Labels
  `gap`, `missing` and `no data` with sample start and count mark outages.
  A 125 ms guard is added on both sides. A zero sample on either normalized
  feed marks a missing time point. Whole symbol intervals crossing a
  missing sample are erased. Only a valid exposure can contribute.
* The carrier model at time t after predicted onset is
  `tone + drift × t + curvature × t² / 2`. Frequency is in Hz, time in seconds.
  The full passband must stay inside the recorded band. Residual start
  uncertainty is ±2 s. Residual midpoint frequency is ±9 Hz, with slopes
  up to about ±0.0134 Hz/s. The data-only route benefits from a shared
  residual track. Large independent oscillator errors can defeat it.
* Approximate delay and Doppler are external **physical** predictions.
  For a planetary return, compute the separate transmit and receive legs.
  The archive-specific geometry in the main receiver is not a general
  ephemeris service. Use per-site packets when predicted paths differ.

## Reading the evidence

The left chart separates 22 protocol pilot positions, 63 message-bearing
positions and gaps. A pilot slot marks its expected position even if the
pilot is absent. Blue indicates the rank of the recovered data tone among
64 alternatives. The right chart compares local timing, carrier or drift
with the final alignment, or with the peer suggestion if no word survived.
Click a row to see its live time, competing peaks and contribution.

A score is a sum of bounded contributions in natural-log units. It cannot
be read as the probability that a message is true. `Without it` is a new,
smaller search that refits the remaining observations, including the data
peak. It never receives the omitted packet. When it reproduces the word,
the report compares that radio's best score for the word with 1,023 random
tone sequences using the same menu. These diagnostics are conditional
on the search and never vote on a candidate.

`decision.json` always carries a status. The `bits` field is the authoritative
77-bit result on success and null otherwise. The optional text display
supports free text and common structured messages. It never calls a network
service or a callsign database. Some valid payloads have no text rendering.

For new deployments, collect independent blank recordings and run the whole
search on each, including all tried frequency and time windows. Repeated
tries change the false-alarm rate. See the [field protocol](../protocol/field.md)
for the sample selection, gates, masks, processing budgets and limits.
