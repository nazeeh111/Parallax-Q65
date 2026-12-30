"""The very small public, receiver-only allowlist. Never glob the archive."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
BASE = "https://data.camras.nl/eve2026/iq/"
FS = 250000
RF = 1299650000
EPOCHS = ("1151", "1158")
SITES = ("dwingeloo", "stockert", "wsrt", "lovell", "markii", "pickmere", "darnhall")
HEADERS = json.loads((ROOT / "protocol/headers.json").read_text())
GEOMETRY = json.loads((ROOT / "protocol/geometry.json").read_text())
IQ = ROOT / "work/iq"


def paths(epoch, site):
    if site not in SITES or epoch not in EPOCHS:
        raise ValueError("not an eligible observation")
    minute = {"1151": "51_21", "1158": "58_22"}[epoch]
    prefix = "" if site in SITES[:2] else "other/"
    stem = prefix + site + f"_venus_2026_10_17_11_{minute}_1299.650MHz_0.25Msps_ci16_le"
    return [
        stem + channel + ".sigmf-meta"
        for channel in ([""] if site == SITES[0] else [".chan0", ".chan1"])
    ]


def data_path(meta):
    if meta not in HEADERS:
        raise ValueError("unknown header")
    return meta.removesuffix("-meta") + "-data"


def allowed():
    items = [h for ep in EPOCHS for site in SITES for h in paths(ep, site)]
    if len(items) != 26 or set(items) != set(HEADERS):
        raise RuntimeError("inventory mismatch")
    return items


def parse_time(s):
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def sanitize(meta):
    """Only take measurement fields. Drop every free-text field and device ID."""
    g = meta["global"]
    (capture,) = meta["captures"]
    if int(capture["core:sample_start"]) != 0 or g.get("core:num_channels", 1) != 1:
        raise ValueError("a single contiguous stream per file is required")
    h = dict(
        rate=g["core:sample_rate"],
        dtype=g["core:datatype"],
        frequency=capture["core:frequency"],
        time=capture["core:datetime"],
        gaps=[
            [a["core:sample_start"], a["core:sample_count"]]
            for a in meta.get("annotations", [])
            if a.get("core:label") == "no data"
        ],
    )
    if (h["rate"], h["dtype"], h["frequency"]) != (FS, "ci16_le", RF):
        raise ValueError("expected EVE 250 kS/s complex signed 16-bit little-endian IQ")
    if not math.isfinite(parse_time(h["time"])) or any(
        type(z) is not int or z < 0 for gap in h["gaps"] for z in gap
    ):
        raise ValueError("invalid time or gap")
    return h


def projected(h):
    """SigMF core subset sufficient to reproduce this experiment offline."""
    return {
        "global": {
            "core:version": "1.0.0",
            "core:datatype": h["dtype"],
            "core:sample_rate": h["rate"],
        },
        "captures": [
            {
                "core:frequency": h["frequency"],
                "core:datetime": h["time"],
                "core:sample_start": 0,
            }
        ],
        "annotations": [
            {
                "core:sample_start": start,
                "core:sample_count": n,
                "core:label": "no data",
            }
            for start, n in h["gaps"]
        ],
    }


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate_pair(root, meta):
    h = sanitize(json.loads((root / meta).read_text()))
    if h != HEADERS[meta]:
        raise ValueError(f"SigMF timing or format changed in {meta}")
    f = root / data_path(meta)
    size = f.stat().st_size
    if size != 401 * FS * 4 or any((i + n) * 4 > size for i, n in h["gaps"]):
        raise ValueError(f"truncated or invalid stream {f.name}, {size} bytes")
    with f.open("rb") as stream:
        start = stream.read(512)
    if (
        start.lstrip()
        .lower()
        .startswith((b"<!doctype", b"<html", b"<?xml", b'{"error"'))
    ):
        raise ValueError("non-IQ response")
    return h


def fetch_one(root, relative):
    """Restart or resume only a validated partial response with a validator."""
    if relative not in allowed() and relative not in {data_path(m) for m in allowed()}:
        raise ValueError("not a receiver file")
    target = root / relative
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    token = part.with_suffix(".validator")
    header = relative.endswith("-meta")
    offset = (
        part.stat().st_size if part.exists() and token.exists() and not header else 0
    )
    expected = json.loads((ROOT / "protocol/streams.json").read_text()).get(relative)
    if offset >= 401000000:
        if offset == 401000000 and digest(part) == expected:
            os.replace(part, target)
            token.unlink(missing_ok=True)
            return
        offset = 0
    options = {"Accept-Encoding": "identity", "User-Agent": "Parallax-Q65/0.1"}
    if offset:
        cached = token.read_text()
        if re.fullmatch(r"[ -~]{1,256}", cached):
            options.update({"Range": f"bytes={offset}-", "If-Range": cached})
        else:
            offset = 0
    with urlopen(Request(BASE + relative, headers=options), timeout=180) as response:
        if response.url != BASE + relative or response.status not in (200, 206):
            raise OSError("unexpected download response")
        size = int(response.headers["Content-Length"])
        if response.status == 200:
            offset = 0
        elif (
            not offset
            or response.headers.get("Content-Range")
            != f"bytes {offset}-{offset + size - 1}/{offset + size}"
        ):
            raise OSError("invalid byte range")
        if not (0 < size < 100000 if header else offset + size == 401000000):
            raise OSError("unexpected content length")
        first = response.read(min(size, 65536))
        if not first or first.lstrip().lower().startswith(
            (b"<html", b"<!doctype", b"<?xml")
        ):
            raise OSError("unexpected body")
        validator = response.headers.get("ETag", response.headers.get("Last-Modified"))
        if offset and validator and cached != validator:
            raise OSError("validator changed during a partial response")
        if not offset:
            token.unlink(missing_ok=True)
        with part.open("ab" if offset else "wb") as out:
            out.write(first)
            if (
                not offset
                and validator
                and not header
                and not validator.startswith("W/")
            ):
                token.write_text(validator)
            while block := response.read(1 << 20):
                if out.tell() + len(block) > size + offset:
                    raise OSError("excess download length")
                out.write(block)
    if part.stat().st_size != size + offset:
        raise OSError("short download, rerun to resume")
    if header:
        h = sanitize(json.loads(part.read_bytes()))
        if h != HEADERS[relative]:
            raise ValueError("changed SigMF header")
        part.write_text(json.dumps(projected(h)) + "\n")
    elif digest(part) != expected:
        token.unlink(missing_ok=True)
        raise ValueError("recording digest changed; refusing to publish file")
    os.replace(part, target)
    token.unlink(missing_ok=True)


def fetch(root=IQ):
    for meta in allowed():
        fetch_one(root, meta)
        if sanitize(json.loads((root / meta).read_text())) != HEADERS[meta]:
            raise ValueError("local header does not match the release")
        fetch_one(root, data_path(meta))
        validate_pair(root, meta)
        if (
            digest(root / data_path(meta))
            != json.loads((ROOT / "protocol/streams.json").read_text())[data_path(meta)]
        ):
            raise ValueError("unexpected SHA-256 for " + data_path(meta))
        print("verified", data_path(meta), flush=True)
