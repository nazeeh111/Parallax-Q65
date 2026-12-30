"""Evaluator side only. Inject freshly drawn words into independent real noise."""

from __future__ import annotations

import hashlib
import secrets

import numpy as np

from field.receiver import encode
from field.sigmf import (
    Pass,
    arrival_time,
    discover,
    observation_tag,
    read_station,
    resolve_track,
)
from parallax.fec import SYNC
from parallax.inject import add_signal, message
from parallax.samples import LEAD, RATE, N

from .core import (
    PIN,
    VERSION,
    checksum,
    digest,
    manifest,
    name,
    procedure,
    require,
    save,
    signed,
)


def anonymous(tag, seed):
    """Keep equality within a trial set without exposing a known blank's fingerprint."""
    labels = [
        hashlib.blake2b(part, key=seed, digest_size=8, person=b"parallax-feed").digest()
        for part in (tag[:8], tag[8:])
        if part != bytes(8)
    ]
    require(labels and bytes(8) not in labels, "missing anonymous feed identity")
    return b"".join(sorted(labels)).ljust(16, b"\0")


def verify_unique(seen, tag):
    for part in (tag[:8], tag[8:]):
        if part == bytes(8):
            continue
        require(part not in seen, "an input feed appeared more than once in the challenge")
        seen.add(part)


def build(inputs, dest, db=-30.0, without_pilots=False, track=Pass()):
    n = len(inputs)
    require(
        2 <= n <= 1024 and n % 2 == 0,
        "give an even number of distinct noise folders from 2 through 1024",
    )
    require(-50 <= db <= -15, "invalid test level in dB")
    folders = [discover(path) for path in inputs]
    m = len(folders[0])
    require(
        all(len(x) == m for x in folders), "use the same number of radios in every noise window"
    )
    require(not dest.exists(), "use a new output path for each challenge")
    for groups in folders:
        arrivals = [arrival_time(g, resolve_track(g, track)) for g in groups]
        known = [a for a in arrivals if a is not None]
        require(
            not known or max(known) - min(known) <= 6.0,
            "one folder contains different time slots",
        )
    seen = set()

    def measure(source, radio):
        paths = folders[source][radio]
        verify_unique(seen, observation_tag(paths))
        return read_station(paths, track)

    assemble(n, m, measure, dest, db, without_pilots)


def assemble(n, m, measure, dest, db, without_pilots, offsets=None):
    """Produce one balanced, concealed packet set from evaluator-only observations."""
    require(2 <= n <= 1024 and n % 2 == 0 and 2 <= m <= 16, "invalid trial dimensions")
    require(-50 <= db <= -15, "invalid test level in dB")
    require(not dest.exists(), "use a new output path for each challenge")
    dest.mkdir(parents=True, mode=0o700)
    (dest / ".gitignore").write_text("*\n")
    public = dest / "packets"
    public.mkdir()
    # No names, absolute times or file paths enter the packet collection.
    seed = secrets.token_bytes(32)
    rng = np.random.default_rng(int.from_bytes(seed, "big"))
    order = list(map(int, rng.permutation(n)))
    positives = set(map(int, rng.permutation(n)[: n // 2]))
    corrected = set()
    cases, answers = [], []
    code = procedure()
    for i, source in enumerate(order):
        truth = message(rng) if i in positives else None
        epoch = rng.uniform([-1.4, -6.0, -0.008], [1.4, 6.0, 0.008])
        token = rng.bytes(16).hex()
        group = []
        for j, k in enumerate(rng.permutation(m)):
            x = measure(source, k)
            verify_unique(corrected, x.tag)
            if truth is not None:
                dt, df, v = epoch + rng.uniform([-0.08, -0.13, -0.001], [0.08, 0.13, 0.001])
                y = add_signal(
                    x,
                    truth,
                    db + rng.uniform(-0.75, 0.75),
                    rng,
                    dt,
                    df,
                    v,
                    rng.uniform(0.10, 0.24),
                )
                if without_pilots:
                    mask = np.isin(np.floor(0.75 * (np.arange(N) / RATE - LEAD - dt)), SYNC)
                    y.iq[:, mask] = x.iq[:, mask]
            else:
                y = x
            data, _ = encode(y, token, anonymous(x.tag, seed))
            with (public / name(i, j)).open("xb") as f:
                f.write(data)
            group.append(digest(data))
        cases.append(group)
        answers.append({"input": source, "truth": truth})
        print("Packed", i + 1, "of", n, flush=True)
    private = {
        "seed": seed.hex(),
        "labels": answers,
        "db": db,
        "without_pilots": without_pilots,
    }
    if offsets is not None:
        private["offsets_hz"] = list(offsets)
    save(dest / "private-answers.json", private)
    description = {
        "format": VERSION,
        "receiver": PIN,
        "procedure": code,
        "radios": m,
        "files": cases,
        "commitment": checksum(private),
    }
    save(public / "manifest.json", signed(description))
    require(manifest(public) == description, "bad packet export")
    print("Challenge", checksum(description))
    print(n, "cases with", m, "radios each.")
    print("The decoder receives only", public)
    print("Keep private-answers.json on the evaluator’s computer.")
