"""Study contract. Fixed filenames prevent the manifest from selecting paths."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "parallax-quiz-4"
PIN = json.loads((ROOT / "protocol/diversity.json").read_bytes())["id"]


def require(test, why):
    if not test:
        raise ValueError(why)


def canonical(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checksum(value):
    return digest(canonical(value))


def procedure():
    """Bind the portable exercise code in addition to the numerical source locks."""
    files = [
        "challenge",
        "blind/__init__.py",
        "blind/__main__.py",
        "blind/core.py",
        "blind/blanks.py",
        "blind/bands.py",
        "blind/make.py",
        "blind/solve.py",
        "blind/grade.py",
        "field/receiver.py",
        "field/commands.py",
        "field/options.py",
        "analysis/stats.py",
    ]
    return checksum({rel: digest((ROOT / rel).read_bytes()) for rel in files})


def save(path, value):
    blob = canonical(value)
    with path.open("xb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    require(path.read_bytes() == blob, "failed write verification")


def load(path):
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= 16000000,
        "bad ledger file",
    )
    return json.loads(path.read_bytes())


def signed(row):
    return {"content": row, "sha256": checksum(row)}


def unpack(row):
    require(
        isinstance(row, dict) and row["sha256"] == checksum(row["content"]),
        "ledger checksum mismatch",
    )
    return row["content"]


def name(i, j):
    return f"case-{i:05d}-{j:02d}.phq"


def manifest(folder):
    row = unpack(load(folder / "manifest.json"))
    require(
        row["format"] == VERSION and row["receiver"] == PIN, "wrong field receiver or format"
    )
    require(row.get("procedure") == procedure(), "different challenge source files")
    n = row["radios"]
    records = row["files"]
    require(
        type(n) is int
        and 2 <= n <= 16
        and isinstance(records, list)
        and 2 <= len(records) <= 1024
        and len(records) % 2 == 0,
        "invalid trial dimensions",
    )
    hashes = set()
    feeds = set()
    events = set()
    for i, group in enumerate(records):
        require(type(group) is list and len(group) == n, "incomplete trial")
        current = set()
        for j, h in enumerate(group):
            require(
                isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h) and h not in hashes,
                "bad or duplicate packet digest",
            )
            f = folder / name(i, j)
            require(
                f.is_file() and not f.is_symlink() and f.stat().st_size == 8192,
                "missing or changed packet",
            )
            packet = f.read_bytes()
            require(digest(packet) == h, "missing or changed packet")
            require(packet[:4] == b"PHQ1" and packet[8:16] != bytes(8), "bad packet identity")
            current.add(packet[24:32])
            for feed in (packet[8:16], packet[16:24]):
                if feed != bytes(8):
                    require(feed not in feeds, "feed reused in the challenge")
                    feeds.add(feed)
            hashes.add(h)
        require(len(current) == 1 and current.isdisjoint(events), "mixed or repeated event")
        events.update(current)
    return row
