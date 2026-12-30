"""Exercise the deployed station and packet-only hub CLIs on all 26 recordings."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import subprocess
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITES = ("dwingeloo", "stockert", "wsrt", "lovell", "markii", "pickmere", "darnhall")


def call(*args):
    return subprocess.run(
        [str(ROOT / "replay"), *args], cwd=ROOT, check=True, text=True, stdout=subprocess.PIPE
    ).stdout


def inspect_packet(data):
    if len(data) != 8192 or data[:8] != b"PLX2\x02\x04\x04\x00":
        raise ValueError("expected four 4-bit symbol maps")
    check = zlib.crc32(data[:124] + bytes(4) + data[128:])
    if check != int.from_bytes(data[124:128], "little"):
        raise ValueError("packet failed CRC")
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "data": data[24],
        "sync": data[25],
        "first": struct.unpack_from("<bbbB", data, 28),
    }


def compare(row, actual):
    if any(key in actual for key in ("listed", "proposed", "converged")):
        raise ValueError("hub leaked private candidates")
    for field in (
        "sync",
        "best_score",
        "gap",
        "attempts",
        "enumerated",
        "alternatives",
        "bp_pass",
    ):
        a, b = actual[field], row[field]
        if a != b and (
            a is None or b is None or not math.isclose(a, b, rel_tol=1.0e-5, abs_tol=1.0e-3)
        ):
            raise ValueError(f"hub differs on {field}: {a} versus {b}")
    if bool(actual["word"]) != row["decode"]:
        raise ValueError("local and family decisions differ on the registered archive")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iq", type=Path, default=ROOT / "work/iq")
    parser.add_argument("--out", type=Path, default=ROOT / "work/packet-check")
    args = parser.parse_args()
    dest = args.out.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    official = json.loads((ROOT / "results/archive.json").read_bytes())
    pin = call("verify").split()[-1]
    if pin != official["receiver"]:
        raise ValueError("different source tree")
    receipts = {}
    fingerprints = set()
    packets = {}
    # Run the CLIs afresh from the recording files. Retain only verified packets.
    for ep in ("1151", "1158"):
        for site in SITES:
            name = ep + "/" + site
            path = dest / (ep + "-" + site + ".plx")
            cache = path.with_suffix(".json")
            if not path.exists():
                call(
                    "station",
                    "--iq",
                    str(args.iq.resolve()),
                    "--site",
                    site,
                    "--epoch",
                    ep,
                    "--output",
                    str(path),
                )
            data = path.read_bytes()
            info = inspect_packet(data)
            state = official["stations"][name]
            if [info["data"], info["sync"]] != [state["live_data"], state["live_sync"]]:
                raise ValueError("wrong station exposure")
            h = state["hypotheses"][0]
            if info["first"] != (
                round(6 * h["lag"]),
                round(h["hz"] / 0.1875),
                round(h["rate"] * 56 / 0.1875),
                h["width"],
            ):
                raise ValueError("wrong local pilot state")
            for tag in (data[8:16], data[16:24]):
                if tag != bytes(8):
                    if tag in fingerprints:
                        raise ValueError("repeated feed")
                    fingerprints.add(tag)
            if cache.exists() and json.loads(cache.read_bytes()) != {
                "id": pin,
                "source": name,
                "hash": info["sha256"],
            }:
                raise ValueError("stored packet or receiver changed")
            if not cache.exists():
                with cache.open("x") as f:
                    json.dump({"id": pin, "source": name, "hash": info["sha256"]}, f)
            receipts[name] = info
            packets[name] = str(path)
            print(name, info["bytes"], info["sha256"][:12], flush=True)
    if len(fingerprints) != 26:
        raise ValueError("not all feeds accounted for")
    checks = {}
    for group in ("0", "1", "both", "0-omit", "1-omit", "both-omit"):
        starts = group.split("-")[0]
        epochs = {"0": ["1151"], "1": ["1158"], "both": ["1151", "1158"]}[starts]
        included = [
            packets[ep + "/" + s]
            for ep in epochs
            for s in SITES
            if not (group.endswith("-omit") and s == "lovell")
        ]
        reply = json.loads(call("hub", *included))
        key = group + "/four4"
        compare(official["rows"][key], reply)
        checks[key] = {
            "packets": len(included),
            "bytes": 8192 * len(included),
            "score": reply["best_score"],
            "accepted": bool(reply["word"]),
        }
        print(key, "consistent", flush=True)
    pending = dest / "packets.partial"
    pending.write_text(
        json.dumps(
            {
                "receiver": pin,
                "feeds": len(fingerprints),
                "stations": receipts,
                "groups": checks,
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n"
    )
    pending.replace(dest / "packets.json")


if __name__ == "__main__":
    main()
