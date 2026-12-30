"""Rebuild numerical tables in isolation and check every published value."""

from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from . import certificates, diversity_audit, line_audit
from .collect import copy_verified
from .summarize import dump, field_study, main_study
from .verify import (
    ROOT,
    audit_archive,
    audit_diversity,
    audit_field,
    audit_interference,
    audit_study,
    check,
    identity,
)


def rebuild(source, target):
    """Read only the inputs. No writes or temporary files under results/."""
    for name in (
        "archive.json",
        "calibration.json",
        "trials.csv.gz",
        "field.csv",
        "interference.csv",
        "diversity.csv",
    ):
        copy_verified(source / name, target / name)
    main_study(target)
    field_study(target)
    line_audit.summarize(target)
    data = diversity_audit.summarize(diversity_audit.read(target))
    dump(target / "diversity-summary.json", data)
    derived = (
        "stations.csv",
        "controls.csv",
        "curves.csv",
        "gain.csv",
        "paired.csv",
        "sensitivity.csv",
        "calibration-splits.csv",
        "summary.json",
        "field-summary.json",
        "interference-summary.json",
        "diversity-summary.json",
    )
    for name in derived:
        check(
            identity(source / name) == identity(target / name),
            "numerical output differs in " + name,
        )
    print(
        "Rebuilt all 11 derived tables and summaries byte for byte, including bootstrap intervals."
    )


def run(root):
    cuts = audit_archive(root)
    freq = audit_study(root, cuts)
    audit_field(root, freq)
    audit_interference(root)
    audit_diversity(root)
    for group in ("main", "field"):
        certificates.attest(root, group)
    line_audit.attest(root)
    diversity_audit.attest(root, diversity_audit.read(root))
    cache = ROOT / "work"
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(
        prefix="parallax-audit-", dir=cache, ignore_cleanup_errors=True
    ) as tmp:
        rebuild(root, Path(tmp))
    print(
        "These checks verify the public evidence. Reproducing the measurements requires receiver IQ."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results")
    run(parser.parse_args().root)


if __name__ == "__main__":
    main()
