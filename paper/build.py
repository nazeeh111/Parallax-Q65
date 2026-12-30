"""Build with python -m paper.build. The partial layout proof stays under work/."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime

from analysis.figures import ROOT

from . import diversity, lines, measurements, methods, supplement
from .layout import Book


def render(partial=False):
    root = ROOT / "results"

    def load(name):
        return json.loads((root / name).read_bytes())

    a = load("archive.json")
    cut = load("calibration.json")
    primary = None if partial else load("summary.json")
    field = None if partial else load("field-summary.json")
    path = ROOT / ("work/paper/preview.pdf" if partial else "paper/Parallax-Q65.pdf")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Use the date of the most recent source data in a deterministic PDF.
    # ReportLab otherwise uses 1 January 2000 for invariant output.
    original_epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if not partial and original_epoch is None:
        sealed = datetime.fromisoformat(load("diversity-reveal.json")["sealed_utc"])
        os.environ["SOURCE_DATE_EPOCH"] = str(int(sealed.timestamp()))
    try:
        b = Book(path, partial)
    finally:
        if original_epoch is None:
            os.environ.pop("SOURCE_DATE_EPOCH", None)
    methods.cover(b, primary, field)
    methods.scope(b)
    methods.geometry(b)
    methods.likelihoods(b)
    methods.design(b, cut)
    methods.archive(b, a, root)
    if primary:
        measurements.outcomes(b, root, primary)
        measurements.bandwidth(b, root)
        measurements.comparisons(b, root, primary)
        measurements.splits(b, root)
    example = (ROOT / "docs/example.html").read_text()
    sample = json.loads(example.split('id="data">', 1)[1].split("</script>", 1)[0])
    supplement.lattice(b, sample)
    witness = (ROOT / "docs/faint-000.html").read_text()
    replicated = json.loads(witness.split('id="data">', 1)[1].split("</script>", 1)[0])
    supplement.example(b, replicated, None if partial else load("fullrate.json"))
    if field:
        measurements.field_results(b, field)
        lines.diagnosis(b, load("audit.json"))
        lines.performance(b, load("interference-summary.json"))
    diversity.principle(b, sample)
    diversity.design(b)
    if not partial:
        diversity.results(b, load("diversity-summary.json"))
        diversity.interpretation(b, root)
    supplement.closing(b)
    supplement.references(b)
    b.close()


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--partial", action="store_true")
    render(args.parse_args().partial)
