# Reproducing the experiments

## Start here

Run commands from the repository root on a Unix-like system with a C11
compiler, Make and Python 3.12. The measured build used CPython 3.12.13,
NumPy 2.3.5 and SciPy 1.18.1 on an arm64 Mac. It uses the CPU throughout.
The software can reuse an existing environment with NumPy and SciPy.
Otherwise the launcher uses uv or the Python venv module to install the
[pinned requirements](../requirements.txt). For a controlled reproduction,
use a fresh project environment.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./replay verify
./field-study --verify
./interference-study --verify
./diversity-study --verify
./replay demo
./listen
```

Use `PARALLAX_PYTHON` to supply the absolute path to another prepared
interpreter. The first four checks validate the source manifests. The
two demos use synthetic data. The field report is a local HTML file and
requires no web server.

## Replay the Venus observations

```sh
./replay
```

This command checks the frozen source and fetches the receiver-only
allowlist from the [CAMRAS IQ collection](https://data.camras.nl/eve2026/iq/)
and its [additional receivers](https://data.camras.nl/eve2026/iq/other/).
It processes both epochs individually before comparing their repeats and
the group excluding Lovell. It does not read the hidden-message seed.
The seven telescopes supplied 26 streams. Budget 10,426,000,000 bytes for
the IQ files alone. Allow several more gigabytes for the full trials.
A default run has no route to a transmitter file or to an unlisted receiver.

For a local archive with the original filenames and directory structure,
specify the folder containing the Dwingeloo and Stockert files, with a
child folder named `other` for the remaining receivers. Paths passed to
`replay` are relative to the repository root unless absolute. With an
installed Python environment, this mode is entirely offline.

```sh
./replay archive --iq /absolute/path/to/iq
```

The original study used locally staged copies of the listed SigMF pairs.
Each capture is 401,000,000 bytes. The intake checks first bytes, lengths,
numeric metadata and the SHA-256 in [streams.json](../protocol/streams.json).
The [projected headers](../protocol/headers.json) retain timing, tuning,
format and gap information. Each numerical input is corrected locally.
If an upstream recording changes, preserve your original and investigate
the discrepancy. Do not relax the manifest or use a similarly named file.

`./replay fetch` only populates the checked local cache. A supported HTTP
validator allows a partial download to continue on rerun. A changed
validator, wrong range, wrong length or wrong digest fails closed.
The fetched metadata is rewritten to the numerical subset. For offline
input, the metadata projection is performed in memory.

The original receiver can mistake a steady carrier for a verified word.
The `replay` commands preserve its historical behavior for research.
Use `./listen` with its additional interference checks for new observations.

The terminal shows the main decisions. The full evidence appears in
`work/replay/archive.json`. Compare it with
[the measured archive output](../results/archive.json). On matching
toolchains they can be identical. On different numerical platforms check
the decisions, pilot statistics and proposed score ranks before comparing
last-bit floating-point details. No rejected bit strings appear in the
published tables.

## Inspect one published network-only recovery

The [field ledger](../results/field.csv) contains 784 public cases.
You can repeat any one of them with the exact field study receiver.
An empty cache needs only the 13 selected 11:58 recordings, 5.213 GB.
The first run builds the 144 off-channel bands once. Later runs verify
the recordings and reuse the checked bands.

```sh
./witness faint-000
./witness faint-003 split-000 --iq work/iq -o work/other-cases
```

The first example uses the first weak pilotless test in the published
order. The second command checks a miss and an array split between two
different messages. Pass one or more exact IDs. Omitting the ID selects
`faint-000`. Supplying `--iq` uses only local files. The command runs the
station and packet-only jobs in separate processes, then compares the
outcome against every field of the published row, including the digest of
the seven concatenated packets. A numerical, work-count or byte difference
returns a nonzero exit code and names the differing columns.

The private output directory contains one folder per case. Open its
`report.html` to compare peaks, data slots and omission decisions.
`stations.csv` lists the raw and compressed solo checks. The evaluator
marks whether any local pilot menu had a point within 1/3 second and
0.6 Hz of the injected track. `witness.json` contains the measurements
and the comparison record. The outputs exclude rejected bit strings,
packet contents, individual receiver names and file paths.

This command reproduces an experiment whose seed is now public. It never
searches the Venus carrier or measures a new success rate. Its receiver
predates the later interference vetoes and therefore differs from
`./listen`. A matching replay of a missed signal counts as a successful
replication and remains a missed decode.

## Dispatch stations separately

On each telescope computer generate one PLX2 packet per slot. For example,
a Dwingeloo host can run

```sh
./replay station --epoch 1158 --site dwingeloo --output work/dwingeloo.plx
```

Choose among `dwingeloo stockert wsrt lovell markii pickmere darnhall`.
The output path must be new. Supply `--iq` to read a different root.
Use `--modes 2 --bits 8` for two byte maps. The default is four maps at
four bits. A calibrated anonymous NumPy block can replace archive input
with `--samples` if it is complex64 with shape (1, 23040) or (2, 23040),
192 samples/s, nominal onset at second 3, sync at −48 Hz and gaps zeroed.

Move the selected epoch’s packets to a clean directory on the coordinator.

```sh
./replay hub reports/*.plx
```

PLX2 has no event tag. Do not mix different events unless deliberately
testing a repeat. The hub applies code checks and the evidence and margin
floors. It has no separate 69-search calibration for an arbitrary field
deployment. The archive command is the authoritative predeclared analysis.
See [the wire formats](wire.md) for both packet layouts.

To rebuild all 14 packets directly from the raw samples and compare the
six principal hub scores, run

```sh
.venv/bin/python -B analysis/check_packets.py --iq work/iq
```

This diagnostic stores the packets privately under `work/packet-check`.
For a fresh check choose a new directory with `--out`. The distributed
check covers all 26 distinct feed fingerprints.

## Reproduce the sensitivity measurements

Read the [main design](../protocol/design.md) and
[second protocol](../protocol/field.md) before running these CPU-intensive
commands. The first uses a caller-selected number of scoring workers. The
second splits workers between stations and the packet-only hub.

```sh
./replay study --iq work/iq --jobs 3
./field-study --iq work/iq --jobs 3
```

The first study channelizes 658 disjoint off-frequency slices for each
epoch, plus the target. The supplement uses 144 other slices from 11:58.
Expect substantial CPU time. The wall clock depends on contention, storage,
architecture and work per case. The entry points verify the receiver,
input files, cache hashes, runtime and completed records on resumption.
Use one writer per study directory. If interrupted, rerun the identical
command and inspect the number of verified cases. Avoid sharing the
contents of `work/`, which include raw samples and candidate lists.

The two original runs were interrupted and resumed locally. The main
run revalidated 199 completed injection cases together with all completed
calibration, archive and control cases. The field run revalidated 130
completed records. Worker counts changed from five to four and from
three to six respectively. This only changes how jobs are scheduled.
The generators derive their randomness from the case identity. Both
source locks, the randomization commitments, input digests and per-case
search limits stayed fixed. The regenerated archive decision file was
identical to the pre-interruption copy.

The main reproduction produces `work/replica/results/` and
`work/replica/sealed.json`. The field reproduction produces
`work/field-replica/export/` and `work/field-replica/sealed.json`.
The release uses `results/sealed.json` and `results/field-sealed.json`
to distinguish those record sets. The original challenges were blinded
through the process interface. Public replays use the **revealed** test
seeds. They cannot serve as a new hidden evaluation. Use
[the challenge tool](challenge.md) for a fresh test.

For a quick independent audit with no numerical dependencies or downloads,
run the following command on the released tables.

```sh
python3 analysis/verify.py
```

The audit reconstructs the 69 search identities, exclusion bands,
false-alarm thresholds, decision flags and both 50% sensitivity points
per search. A second monotone fitting algorithm checks the crossings.
It also independently counts the attainable calibration ranks for the
[equal-rate check](../results/calibration-splits.csv) and verifies every
point on all 69 averaged curves.
It validates the field commitments, trial partition, packet budget,
vetoes and outcome counts. It cannot reconstruct missing IQ from
a checksum or prove that the local commitment was made externally.

For a deeper numerical audit use NumPy from the prepared environment.

```sh
.venv/bin/python -B -m analysis.recheck
```

This repeats the portable audit, regenerates the hidden messages with
the revealed seeds and checks the independent CRC and encoding receipts.
It builds all eleven derived tables and summaries in a temporary directory,
including the 2,000-draw paired intervals, then compares them byte for
byte with the release. A failure on another numerical platform warrants
checking the named file and any floating-point or generator differences.
The command leaves the published results intact.

To rebuild the tables from the portable trial data, run

```sh
.venv/bin/python -B -m analysis.summarize
.venv/bin/python -B -m analysis.figures --demo work/example/decision.json
```

The second command expects the default simulation created with
`./listen demo pilotless -o work/example`. The [results guide](../results/README.md)
defines the tables and the limits on inference. The report uses the same
figures as the repository. For its optional build, install ReportLab 4.4.10
and use `python -m paper.build` from the root. The default PDF timestamp
comes from the last study seal so it stays fixed across rebuilds. An
explicit `SOURCE_DATE_EPOCH` takes precedence.

## Reproduce the illustrated radio groups

```sh
./witness faint-000 --subsets --jobs 4 -o work/illustration
cmp work/illustration/faint-000/subsets.html docs/subsets.html
python3 -m analysis.cover
python3 -m analysis.share
node tests/subsets.mjs
```

The first command regenerates the seven packets and checks the field
ledger before replaying the 119 additional groups. It can take much longer
than a single witness. This post-study diagnostic is separate from all
four frozen experiments. The browser report embeds the complete result.
Small changes in floating-point scores or work counts on another platform
can affect the byte comparison. Read [the example](experiment.md) for the
outcomes. The original 43-field witness comparison still applies.

The cover command uses only Python’s standard library and the original
`faint-000.html`. The optional share image requires the report’s ReportLab
version plus Poppler’s `pdftoppm`. Its PNG compression may vary by platform.
The Node test checks the offline controls with a document model.

## Reproduce the follow-up interference controls

```sh
./interference-study --verify
./interference-study --iq work/iq --jobs 4
PYTHONPATH=src:. .venv/bin/python -B -m analysis.line_audit --from-cases work/interference-replica --root work/line-audit
```

The follow-up reads the 11:51 recordings at the 144 offsets that the
second study used at 11:58. It preserves the gaps. Its controls and
mixed-signal cases pass through both complete receiver searches.
Each variant runs separately on one packet per station. It uses its
own study lock, seed, directory and ledger. The public checker
`python3 analysis/verify.py` covers all four experiments. With NumPy,
`python3 -m analysis.line_audit` rebuilds the follow-up summaries and
compares every positive-trial receipt with an independent reconstruction.

## Test the frequency safeguards on earlier samples

```sh
./diversity-study --verify
./diversity-study --iq work/iq --jobs 4
PYTHONPATH=src:. .venv/bin/python -B -m analysis.diversity_audit --from-cases work/diversity-replica --root work/frequency-audit
```

This is a new 950-case test on seconds 125 through 245 of each recording,
before the expected echo. It includes 299 ordinary blank groups and
299 trials with phase-modulated interference. Each group passes through
both packet formats with and without narrowband filtering. The hub
compares the same search with and without a frequency-deletion veto.
See the [protocol](../protocol/diversity.md) for the time windows,
off-channel selection and exact search limits.

## Extra checks and construction

```sh
.venv/bin/python -m pip install pytest
make test PYTHON=.venv/bin/python
node tests/report.mjs
PYTHONPATH=src:. .venv/bin/python -B tools/validate_rf.py
PYTHONPATH=src:. .venv/bin/python -B tools/validate_array.py
PYTHONPATH=src:. .venv/bin/python -B tools/validate_bands.py
```

The optional Node check exercises offline report interactions with an
in-memory document model. The three last commands require the receiver cache.
The two RF tests inject at the original sample rate in development bands only. The
first checks a single radio and its likelihood packet. The second writes
one temporary two-byte-per-component capture at a time, runs the actual
field station and hub commands and records a separate full-rate result.
The final command repackages recorded development noise into seven
different SigMF formats and exercises the complete blind band workflow.

The replay uses the pinned geometric predictions. Recomputing them is
optional. The builder uses JPL DE421 from
[skyfield-data](https://github.com/brunobord/skyfield-data/tree/281a151782adcf543c6ed2c8f1891dc17eaac0d2/skyfield_data/data),
with the SHA-256 in [geometry.json](../protocol/geometry.json).
The measured build used these source revisions.

| Package | Revision |
|---|---|
| [Skyfield](https://github.com/skyfielders/python-skyfield) | `31a6ed7584cd09b6e48e07546a4b5921e1cd5bb4` |
| [jplephem](https://github.com/brandon-rhodes/python-jplephem) | `810ff57244f82bb55624aa201b4a9706419c4800` |
| [SGP4](https://github.com/brandon-rhodes/python-sgp4) | `b0d4f2c1d9736d9b4f2ce07e9bcb7384d3bf6b51` |
| [certifi](https://github.com/certifi/python-certifi) | `bf6a4859116b0cba96673893e394298bbe529b1f` |

With those modules installed in the selected environment, run the builder
from a separate directory so the frozen inputs remain intact.

```sh
mkdir -p work/geometry-check/protocol
(cd work/geometry-check && ../../.venv/bin/python ../../tools/geometry.py /path/to/de421.bsp)
diff -u protocol/geometry.json work/geometry-check/protocol/geometry.json
```

The round trip is about 280.5 seconds. The capture starts one second before
the transmit file, which contains another second of lead-in. This puts the
first pilot about 282.5 seconds into the recording.

The fixed Earth orientation value, receiver coordinates, two-leg geometry
and approximation checks are in [the builder](../tools/geometry.py). A
small difference in Earth orientation or a newer orbit solution can alter
a predicted residual, even when both models describe the same observation.

## Check a fresh replication without changing published results

The following commands use the four finished reproduction directories.
Use a new output directory. The original case timestamps cannot be
reproduced, so a replica has a different seal. Use its own seal and reveal.

```sh
PYTHONPATH=src:. .venv/bin/python -B -m analysis.collect \
    --main work/replica --field work/field-replica \
    --interference work/interference-replica --diversity work/diversity-replica \
    --out work/replication-audit
.venv/bin/python -B -m analysis.recheck --root work/replication-audit
```

This command verifies the private case hashes and trial labels, generates
codeword receipts, recomputes the tables and runs the independent numerical
audit. It does not write to the tracked results directory. It checks the
published packet-only receipts against the replicated archive. To
independently regenerate the receipts on another platform, run the packet
check with a new output directory and supply its `packets.json` via
`--packets`. To collect only the first two experiments, omit both
follow-up paths and skip the final four-study command.
