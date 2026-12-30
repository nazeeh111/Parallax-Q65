"""Post-seal grading and public, payload-free tables."""

import csv
import gzip
import hashlib
import io
import json

from .challenge import hidden
from .corpus import offsets
from .decisions import decision, solo_conflicts, statistic
from .freeze import canonical, check, write
from .protocol import cases, families
from .study import ALL, keyfile, load

FIELDS = (
    "case",
    "band_hz",
    "method",
    "pilot",
    "score",
    "gap",
    "bp_searches",
    "list_trials",
    "crc_words",
    "proposed_exact",
    "matched",
    "detection",
    "accepted",
    "exact",
    "solo_veto",
    "bp_converged",
    "bp_exact",
    "path",
)


def export(root, out, replica=False):
    """Require all expected cases and a sealed ledger before opening truth."""
    lock = check()
    pin = lock["id"]
    seal = json.loads((root / "sealed.json").read_bytes())
    if (
        seal["receiver"] != pin
        or hashlib.sha256(canonical(seal["records"])).hexdigest() != seal["root"]
    ):
        raise ValueError("bad case ledger")
    expected = {c.key for g in ALL for c in cases(g)}
    if set(seal["records"]) != expected:
        raise ValueError("not all cases committed")
    out.mkdir(parents=True, exist_ok=True)
    secret = keyfile(root, lock, replica)
    cut = json.loads((root / "calibration.json").read_bytes())
    bands = offsets()
    family = tuple(families())
    ledger = out / "trials.csv.gz"
    tmp = ledger.with_suffix(".partial")
    count = 0
    with tmp.open("wb") as file:
        with gzip.GzipFile(
            filename="", fileobj=file, mode="wb", mtime=0, compresslevel=6
        ) as gzip_file:
            with io.TextIOWrapper(gzip_file, encoding="ascii", newline="") as text:
                table = csv.writer(text, lineterminator="\n")
                table.writerow(FIELDS)
                for kind in ALL:
                    for case in cases(kind):
                        rec = load(root, case, pin)
                        if seal["records"][case.key] != rec["record_sha256"]:
                            raise ValueError("result changed since seal")
                        if kind == "archive":
                            continue
                        rows = rec["scores"]
                        label = hidden(secret, case) if kind == "inject" else None
                        for key in family:
                            row = rows[key]
                            d = decision(key, row, cut)
                            correct = label is not None and row["proposed"] == label
                            veto = (
                                bool(solo_conflicts(key, rows))
                                if key.split("/")[-1] in ("pair8", "four4")
                                else False
                            )
                            table.writerow(
                                (
                                    case.key,
                                    int(bands[case.band]),
                                    key,
                                    row["sync"],
                                    statistic(row),
                                    row["gap"],
                                    row["attempts"],
                                    row["enumerated"],
                                    row["alternatives"],
                                    int(correct),
                                    int(d["matched"]),
                                    int(d["detection"]),
                                    int(d["decode"]),
                                    int(correct and d["decode"]),
                                    int(veto),
                                    len(row["converged"]),
                                    int(label is not None and label in row["converged"]),
                                    row["method"] if d["decode"] else "",
                                )
                            )
                            count += 1
    if count != (len(expected) - 1) * len(family):
        raise ValueError("wrong result count")
    tmp.replace(ledger)
    for name in ("calibration", "archive", "runtime"):
        write(out / (name + ".json"), json.loads((root / (name + ".json")).read_bytes()))
    write(
        out / "reveal.json",
        {
            "receiver": pin,
            "seed": secret.hex(),
            "record_root": seal["root"],
            "record_count": len(expected),
            "sealed_utc": seal["time"],
            "rows": count,
        },
    )
    print("Graded", count, "control and injection results", flush=True)
