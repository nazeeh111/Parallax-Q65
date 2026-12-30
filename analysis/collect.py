"""Collect completed, sealed studies into a new directory and audit every record."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from .verify import ROOT, audit_archive, audit_field, audit_study, check, identity, load


def copy_verified(src, out):
    if out.exists():
        check(identity(src) == identity(out), "refusing to replace " + out.name)
        return
    with src.open("rb") as source, out.open("xb") as dest:
        shutil.copyfileobj(source, dest)
        dest.flush()
        os.fsync(dest.fileno())
    check(identity(src) == identity(out), "failed receipt copy")


def collect(main, field, out, packets):
    """Require both seals and source locks before entering any post-score analyses."""
    from .audit_cases import primary, supplemental
    from .certificates import attest, build
    from .summarize import field_study, main_study

    check(not out.exists(), "use a new audit directory")
    inputs = main / "export" if (main / "export/reveal.json").is_file() else main / "results"
    supplement = field / "export"
    s1, s2 = load(main / "sealed.json"), load(field / "sealed.json")
    check(len(s1["records"]) == 1715 and len(s2["records"]) == 784, "incomplete seal")
    check(load(inputs / "reveal.json")["record_root"] == s1["root"], "inconsistent main seal")
    check(
        load(supplement / "field-reveal.json")["root"] == s2["root"], "inconsistent field seal"
    )
    out.mkdir(parents=True)
    for name in (
        "archive.json",
        "calibration.json",
        "trials.csv.gz",
        "runtime.json",
        "reveal.json",
    ):
        copy_verified(inputs / name, out / name)
    for name in ("field.csv", "field-reveal.json"):
        copy_verified(supplement / name, out / name)
    copy_verified(main / "sealed.json", out / "sealed.json")
    copy_verified(field / "sealed.json", out / "field-sealed.json")
    copy_verified(packets, out / "packets.json")
    cuts = audit_archive(out)
    private = {}
    for group, source, run, prefix in (
        ("main", main, primary, ""),
        ("field", field, supplemental, "field-"),
    ):
        private[group] = run(source)
        print(group, private[group]["records"], "case records consistent", flush=True)
        build(group, source, out / (prefix + "certificates.json.gz"))
        attest(out, group)
    (out / "audit.json").write_text(
        json.dumps(private, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )
    main_study(out)
    field_study(out)
    freq = audit_study(out, cuts)
    audit_field(out, freq)
    print("Completed the integrity, decision and sensitivity checks in", out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--main", type=Path, default=ROOT / "work/replica")
    p.add_argument("--field", type=Path, default=ROOT / "work/field-replica")
    p.add_argument("--packets", type=Path, default=ROOT / "results/packets.json")
    p.add_argument("--interference", type=Path, help="completed 720-case follow-up")
    p.add_argument("--diversity", type=Path, help="completed 950-case follow-up")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if (a.interference is None) != (a.diversity is None):
        p.error("provide both follow-up directories together")
    collect(a.main, a.field, a.out, a.packets)
    if a.diversity:
        from . import diversity_audit, line_audit
        from .verify import audit_diversity, audit_interference

        line_audit.collect(a.interference, a.out)
        diversity_audit.collect(a.diversity, a.out)
        line_audit.attest(a.out)
        line_audit.summarize(a.out)
        audit_interference(a.out)
        rows = diversity_audit.read(a.out)
        labels = diversity_audit.attest(a.out, rows)
        diversity_audit.private_records(a.diversity, a.out, rows, labels)
        from .summarize import dump

        dump(a.out / "diversity-summary.json", diversity_audit.summarize(rows))
        audit_diversity(a.out)
        print("Verified and collected all four experiments.")


if __name__ == "__main__":
    main()
