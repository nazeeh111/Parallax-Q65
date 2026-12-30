"""Verify the source snapshot and study design before scoring."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .catalog import ROOT, digest


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical(obj):
    return (
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial")
    with tmp.open("wb") as f:
        f.write(canonical(obj))
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def pinned():
    inputs = [
        "Makefile",
        "replay",
        "run.py",
        "requirements.txt",
        "protocol/brief.md",
        "protocol/design.md",
        "protocol/geometry.json",
        "protocol/streams.json",
        "protocol/headers.json",
        "tools/geometry.py",
        "tools/validate_rf.py",
    ]
    for d in ("src", "vendor/q65"):
        inputs.extend(
            str(p.relative_to(ROOT))
            for p in (ROOT / d).rglob("*")
            if p.suffix in (".py", ".c", ".h", ".txt")
        )
    return {s: digest(ROOT / s) for s in sorted(inputs)}


def check():
    lock = json.loads((ROOT / "protocol/freeze.json").read_text())
    current = pinned()
    if (
        current != lock["inputs"]
        or hashlib.sha256(canonical(current)).hexdigest() != lock["id"]
    ):
        changed = [
            k
            for k in set(current) | set(lock["inputs"])
            if current.get(k) != lock["inputs"].get(k)
        ]
        raise ValueError(
            "receiver or plan differs from frozen version: " + repr(sorted(changed))
        )
    return lock
