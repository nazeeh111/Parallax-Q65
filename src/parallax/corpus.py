"""Deterministic sampling frame. The archive carrier is a separate extraction."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from .catalog import EPOCHS, IQ, ROOT, SITES, data_path, digest, paths, validate_pair
from .front import DIAL, channelize, predict, valid_times
from .samples import Block, N

DEV = (-7100, -5300, 6100, 7900)
BANDS = ROOT / "work/baseband"
N_CAL = 199
N_NEG = 299
N_INJ = 128
N_MISMATCH = 32
N_TRIALS = N_CAL + N_NEG + N_INJ + N_MISMATCH


def offsets():
    # Same RF offsets at every station (relative to the prediction).
    # Exclude the echo band, direct zero-IF neighbourhood and the dev set.
    a = np.arange(-110000, 45000, 204)
    a = a[(abs(a - DIAL) >= 3300) & (abs(a + 32500) >= 2800)]
    for off in DEV:
        a = a[abs(a - off) >= 300]
    if len(a) < N_TRIALS:
        raise RuntimeError("not enough disjoint off-bands")
    return np.random.default_rng(17102026).permutation(a)[:N_TRIALS]


def _marker(stage, ep, site):
    return BANDS / stage / ep / (site + ".json")


def _array(stage, ep, site):
    return BANDS / stage / ep / (site + ".npy")


def check_files(root, ep, site):
    h = []
    for m in paths(ep, site):
        validate_pair(root, m)
        f = root / data_path(m)
        if f.stat().st_size != 401000000:
            raise ValueError(f"not the 401 s release {m}")
        h.append(digest(f))
    return h


def prepare(stage, root=IQ):
    """Pin the time streams and projection. A cache hit is validated before reuse."""
    if stage not in ("off", "echo"):
        raise ValueError("unsupported stage")
    frequencies = offsets() if stage == "off" else np.array([DIAL])
    fingerprint = hashlib.sha256(frequencies.astype("<i8").tobytes())
    for filename in ("samples.py", "front.py", "catalog.py", "corpus.py"):
        fingerprint.update(Path(__file__).with_name(filename).read_bytes())
    for filename in ("headers.json", "geometry.json"):
        fingerprint.update((ROOT / "protocol" / filename).read_bytes())
    source_id = fingerprint.hexdigest()
    all_inputs = set()
    receipts = {}
    pin = ROOT / "protocol/streams.json"
    expected = json.loads(pin.read_text())
    for ep in EPOCHS:
        for site in SITES:
            meta = paths(ep, site)
            hashes = check_files(root, ep, site)
            if all_inputs.intersection(hashes) or len(set(hashes)) != len(hashes):
                raise ValueError("duplicated receiver stream")
            all_inputs.update(hashes)
            for m, h in zip(meta, hashes):
                receipts[data_path(m)] = h
                if h != expected.get(data_path(m)):
                    raise ValueError("input hash disagrees with freeze")
            output = _array(stage, ep, site)
            receipt = _marker(stage, ep, site)
            output.parent.mkdir(parents=True, exist_ok=True)
            if receipt.exists():
                rec = json.loads(receipt.read_text())
                if (
                    rec.get("source") == source_id
                    and rec["inputs"] == hashes
                    and output.exists()
                    and digest(output) == rec["output"]
                ):
                    print("validated", stage, ep, site, flush=True)
                    continue
                raise ValueError(
                    f"stale or damaged cache {receipt}, choose a clean work directory"
                )
            st, c = predict(ep, site)
            valid = valid_times(ep, site)
            # Use a temporary file and publish the receipt last.
            tmp = output.with_suffix(".partial")
            result = np.lib.format.open_memmap(
                tmp, mode="w+", dtype="<c8", shape=(len(frequencies), len(meta), N)
            )
            for k, m in enumerate(meta):
                x = np.memmap(root / data_path(m), dtype="<i2", mode="r").reshape(-1, 2)
                y = channelize(x, st, c, frequencies)
                y[:, ~valid] = 0
                if not np.isfinite(y).all() or np.any(np.sum(abs(y), axis=1) == 0):
                    raise ValueError("nonfinite or empty baseband")
                result[:, k] = y
                del y, x
            result.flush()
            del result
            tmp.replace(output)
            ready = receipt.with_suffix(".ready")
            ready.write_text(
                json.dumps(
                    {"source": source_id, "inputs": hashes, "output": digest(output)}
                )
                + "\n"
            )
            ready.replace(receipt)
            print("prepared", stage, ep, site, len(frequencies), flush=True)
    if len(all_inputs) != 26:
        raise ValueError("incomplete array")
    return receipts


def read(stage, ep, site, index):
    if stage not in ("off", "echo") or ep not in EPOCHS or site not in SITES:
        raise ValueError("unknown observation")
    if not _marker(stage, ep, site).is_file():
        raise ValueError("missing completion record")
    a = np.load(_array(stage, ep, site), mmap_mode="r", allow_pickle=False)
    if not 0 <= index < len(a):
        raise ValueError("bad band index")
    return Block(np.array(a[index], copy=True))
