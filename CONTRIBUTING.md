# Testing a change

Use a separate branch for a new receiver. All four published protocols bind
source hashes to their measurements. Changing the source and replacing the
old manifest would break the provenance of those observations.

For a change to a command, test it from the repository root on the same
format of data a field user would provide. Include a reproducible synthetic
case, a blank and an adverse case. For a numerical change, state which
physical or statistical assumption changed. Before testing another sky
event, write down the receiver version, tuning range, number of retries,
selection rule, control set and unit of uncertainty.

```sh
make test PYTHON=.venv/bin/python
node tests/report.mjs
node tests/subsets.mjs
python3 analysis/verify.py
.venv/bin/python -B -m analysis.recheck
```

A new front end should test the original capture rate as well as the
narrowband path. A new fusion rule should demonstrate how it prevents
a repeated feed, a second polarization or a second proposed alignment
from becoming an extra vote. Compare all methods on the same noise draws.

Do not post raw captures, packets from private observations, filenames
containing identifying metadata, answer keys, speculative decodes or
secrets. A useful issue includes the commit, public or simulated fixture,
command, operating system, CPU architecture and observed decision. The
[testing notes](docs/testing.md) explain what the current checks cover.
