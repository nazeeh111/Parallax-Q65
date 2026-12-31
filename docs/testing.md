# What each check can establish

The observed sky, the hidden challenges and the engineering fixtures answer
different questions. A passing fixture cannot change the predeclared
observational verdict.

| Check | Evidence it supplies |
|---|---|
| Source lock | The supplied code and design hash to the recorded local commitment. |
| Cube and exposure checks | Each input digest matches the recording inventory. A time mask computed from the projected headers reproduces the slot counts. |
| Upstream comparison | The independent matrix and C accumulator agree on 329 payloads including basis vectors. Pad, check-symbol and transmitted-symbol damage fail the tests. |
| Information-set search | A word can be reconstructed from a full-rank subset of received symbols even with missing data. |
| Quantizers | Wire-length, format, checksum, duplicate and erasure checks pass. The complex format preserves positive and negative test tones. |
| Data-only search | Direct evaluation over all tones matches the interleaved calculation, even in a deliberately ill-conditioned example. Constant observations contribute zero overlap. |
| Sensitivity | Independent monotone regression, exact plateau handling, crossed and uncrossed grids and a brute-force paired bootstrap agree. |
| Portable challenge | Incomplete submissions, alternate keys, repeated inputs, damaged packets and incorrect CRC fields fail. |
| Offline report | Unit tests exercise all six statuses, sorting, filtering, alignment axes, station details, frequency deletions and JSON export. |
| Calibration splits | Small pools can be enumerated directly. On the complete study the independent checker counts every attainable calibration threshold and checks all 621 curve points. |
| Field audit | The packet-only replay must reproduce each decision and station receipt. Tests alter the order statistic, contributions, CRC and claimed verdict fields. |
| One-case replay | The recovered `faint-000`, missed `faint-003` and conflicting `split-000` examples each reproduced all 43 published fields, including the packet digest. |

## Full-rate tests

The main [single-dish fixture](../tools/validate_rf.py) adds a known codeword
on a reserved Dwingeloo development band at 250,000 complex samples/s. It
measures −23.8669 dB against a target of −24 dB. The first test uses all
85 slots and the standard likelihood packet.

The [multi-dish fixture](../tools/validate_array.py) runs the full field
path at the original rate. It uses the first feed at each site on the
reserved −5,300 Hz development channel after geometric correction. It adds
the generated signal only during data slots. The physical clock drift,
carrier offset and phase ripple are applied at the original rate. It then
writes anonymous temporary SigMF, makes seven packets and runs the normal
packet-only hub. No receive signal from the sky experiment was added to
an injection.

Two issues were found during integration. Rounding a weak complex sinusoid
to the nearest integer sample biased its fundamental amplitude. At the
Dwingeloo test level this would shift the power by about −1.29 dB. At
WSRT it would erase the addition entirely. The current full-rate array
fixture uses stochastic rounding of the sum. It retains the original
±0.25 dB power tolerance and checks the power in the interior of active
data intervals after filtering. The field command also now accepts small
negative drifts and curvatures in scientific notation.

The seven-radio test recovered the 77-bit word and all seven
omission runs agreed. One individual full-precision search and one
individual packet search also succeeded. The test therefore cannot be
counted as a network-only recovery. Its [receipt](../results/fullrate.json)
includes per-source digests, sample counts, quantization diagnostics and
measured power. Repeating the full-rate fixture with the first two
interference safeguards produced the same receipt. The final moving filters
and deletion test also preserved that receipt. An independent replay
from those seven packets checked all 65 deletion budgets. The last
passing budget was 17 frequencies per radio. Neither development fixture
enters the blind-trial tables.

## Exhaustive group replay

The [worked example](experiment.md) is an analysis of a known injection
after grading. We compared a direct replay with the `./witness --subsets`
command on the same recordings. Tests independently enumerate all 127
nonempty station groups and the cases where adding one station changes a
match into a refusal. They check worker inputs, malformed rows, all six
variable outcomes of a three-radio example in every combination, and
the report’s links between the switches and the recorded decisions.
The command for new observations uses the same presentation but runs the
current field receiver. It checks the original full-array claim first.

## Private-record audit

After reproducing the first two studies, an operator with the local
records can also check their individual seals, freshly derive the 77-bit
test labels from the revealed seeds and verify every accepted word again.

```sh
PYTHONPATH=src:. .venv/bin/python -B -m analysis.audit_cases main work/replica
PYTHONPATH=src:. .venv/bin/python -B -m analysis.audit_cases field work/field-replica
```

This audit outputs aggregate counts. It reads the post-seal reveal in the
reproduction directory. Each new local ledger has its own root because
individual records contain timings. The portable audit uses the public
manifests and tables and requires no private records.
The corresponding follow-up checks live in
[`analysis.line_audit`](../analysis/line_audit.py) and
[`analysis.diversity_audit`](../analysis/diversity_audit.py). See the
[single collection command](reproduce.md#check-a-fresh-replication-without-changing-published-results)
for an audit across all four studies.

## A download interrupted in the middle

The command below uses one cached 401 MB recording. It simulates a loss
after 1,051,693 bytes, validates the range request and compares the
reconstructed file to the pinned SHA-256. A second call verifies that
the completed copy is reused. This tests the download logic locally.
It does not measure availability or range support of the archive server.

```sh
PYTHONPATH=src .venv/bin/python -B tools/validate_resume.py
```

## Installation and replay checks

A clean copy without a build directory produced the same native library
on the test Mac. Starting with a bare CPython 3.12.13 interpreter,
`./listen` created a project environment and installed NumPy 2.3.5 and
SciPy 1.18.1 via pip from verified local package contents. Both demos
passed. A blind replay from the seven packets matched the complete
example decision. The registry connection from this host was unavailable.
The normal online installation path was not tested here.

The default `./replay` command was tested in an isolated copy with the
locally staged public recordings. The only file in its results directory
was the frozen calibration. It had no archive verdict, test seeds,
compiled decoder or channel cache. The replay reproduced the published
decisions and station traces byte for byte. This host blocked direct
terminal connections to the live archive, so this check covered the
completed-cache path. We tested range recovery on a local fixture.
The six primary packet-only hub jobs agreed with the full pipeline on
scores and decisions. Rebuilding all geometric tracks from the ephemeris
also reproduced the published JSON byte for byte. These are same-platform
replays and do not establish bitwise equality on every architecture.

The report logic was tested against generated records and every verdict
using an in-memory document model. The local interactive browser preview
was unavailable during this check. The paper uses separate vector figures.


## Challenge and interference checks

The portable exercise has four independent command stages. A local smoke
run created four masked test windows from seven development feeds, decoded
the packet sets, audited each result in a clean process and verified that
the response digest matched the evaluator’s scorecard. The two injected
cases and two blanks check every file boundary. They have no role in any
claimed recovery or false-alarm rate.

The [wideband exercise](../tools/validate_bands.py) repackages those four
development channels into seven temporary SigMF pairs. It uses seven
different sample rates from 3,072 to 5,999 samples/s, signed and unsigned
integer samples, both byte orders, floating-point formats, a gap, different
RF centers and different start times. The carrier and UTC time in this
fixture are invented. The command tests planning, generation, packet-only
decoding, cold replay and scoring. Each rerun draws new random messages.

The interference tests independently enumerate all 720 permutations of
a small score matrix with repeated columns and a missing row. They check
the implemented mean and variance against direct enumeration. A search
on a simulated pure carrier demonstrates a checksum-valid but unmodulated
word. The field veto suppresses it. Another fixture puts a drifting carrier
over a pilotless message, then goes through the complete public field path.
The station filter must preserve gaps and leave a short coherent burst alone.

The frequency check also uses a small exhaustive reference. It tries
all subsets of four labelled frequencies at each of three receivers and
every combination of those choices. The test then verifies the scale by
enumerating all 5,040 permutations of the seven slots. In the full
waveform example the audit independently checks the scores at all 65
settings, including the first budget at which the word can fail. One
fixture varies samples before a gap and verifies that the filter produces
identical samples after the gap when the same notch is applied.

The frozen measurement code precedes result analysis. Each paper table
uses the released ledgers. Keep ordinary blanks, line-only cases, false
pilots, disagreements and mixed-signal measurements separate when
interpreting error rates.
