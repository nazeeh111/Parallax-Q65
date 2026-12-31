"""Reproduce a field decision without giving the solver the claimed answer.

The packet reader and search are the shipping receiver. The checks on a
release use direct sinusoid inner products and pairwise time exchanges,
separate from the receiver's FFT and doubly centered order calculation.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

from analysis.certificates import measured, predicted
from analysis.verify import check, source
from parallax import fec
from parallax.wire import unpack

from .packet import LENGTH, read
from .receiver import decode


def load_packets(files):
    check(2 <= len(files) <= 16, "give two to sixteen station packets in the original order")
    check(
        all(p.is_file() and not p.is_symlink() and p.stat().st_size == LENGTH for p in files),
        "each packet must be a regular 8192-byte file",
    )
    return [p.read_bytes() for p in files]


def record(packets):
    result = decode(packets)
    for row, data in zip(result["stations"], packets, strict=True):
        row["packet_sha256"] = hashlib.sha256(data).hexdigest()
    if result["bits"] and result["format"] == "phase":
        # Display only. Derive the complete sensitivity curve after the
        # decision, with the exact same fixed word, alignment and scales.
        from resilience.evidence import _selected, residuals

        word = fec.reference(result["bits"])
        arrays = [
            _selected(p, r, word, True)
            for p, r in zip(packets, result["stations"], strict=True)
        ]
        x, scale = residuals(arrays, word)
        result["frequency_loss"] = {
            "array": (x.sum(axis=0) / scale[-1]).tolist(),
            "stations": (x / scale[:-1, None]).tolist(),
        }
    return result


def pairwise_scale(scores):
    """Permutation standard deviation from all pairwise row differences."""
    n = len(scores)
    i, j = np.triu_indices(n, k=1)
    differences = scores[i] - scores[j]
    variance = differences.var(axis=1).sum() / (n - 1)
    return math.inf if variance <= 1e-12 else math.sqrt(variance)


def pairwise_order(scores):
    """Compare each diagonal term against the other slots."""
    excess = (np.diag(scores) - scores).sum() / len(scores)
    return float(excess / pairwise_scale(scores))


def check_deletions(matrices, labels, report, profile=None):
    """Independently remove columns and test the claimed worst-case radius."""
    q = report["budget"]
    radius = report["radius"]
    check(q == 3 and q <= radius < 64 and report["passed"], "invalid deletion radius")
    spread = [pairwise_scale(m) for m in matrices]
    joint_scale = pairwise_scale(np.sum(matrices, axis=0))
    priorities = []
    for m in matrices:
        weights = []
        for label in set(labels):
            ix = np.flatnonzero(labels == label)
            excess = float(m[ix, ix].sum() - m[:, ix].sum() / len(m))
            if excess > 0:
                weights.append((excess, label))
        priorities.append([label for _, label in sorted(weights, reverse=True)])
    # Recalculate with real column deletions at the required budget and
    # on both sides of the claimed decision boundary.
    for size in range(65) if profile else sorted({q, radius, radius + 1}):
        excess = []
        for m, order in zip(matrices, priorities, strict=True):
            remaining = m.copy()
            remaining[:, np.isin(labels, order[:size])] = 0
            excess.append(np.trace(remaining) - remaining.sum() / len(m))
        group = math.fsum(excess) / joint_scale
        local = np.divide(excess, spread)
        support = int((local >= 1.5).sum())
        check((group >= 5 and support >= 2) == (size <= radius), "wrong diversity radius")
        if profile:
            check(
                abs(group - profile["array"][size]) <= 0.0001
                and np.allclose(
                    local, [r[size] for r in profile["stations"]], atol=0.0001, rtol=0
                ),
                "incorrect frequency-loss curve",
            )
        if size == q:
            check(
                np.allclose(local, report["individual"], atol=0.0001, rtol=0)
                and abs(group - report["agreement"]) <= 0.0001
                and support == report["support"],
                "independent frequency deletion differs",
            )


def tones(packet, row, word):
    """Reconstruct every selected data tone in physical units without an FFT bank."""
    bank = read(packet).bank
    model = row["selected"]
    start = round(192 * (3 + model["offset_s"]))
    samples = start + 256 * fec.DATA[:, None] + np.arange(256)
    valid = bank.live[samples].all(axis=1)
    check(np.array_equal([row["slots"][i] != "-" for i in fec.DATA], valid), "gap mismatch")
    t = (samples - start) / 192 - 85 * 2 / 3
    cycles = t * (model["frequency_hz"] + 0.5 * model["drift_hz_s"] * t)
    signal = bank.z[:, samples] * np.exp(-2j * np.pi * cycles) * valid[:, None]
    frequencies = -48 + 1.5 * (1 + word)
    basis = np.exp((-2j * np.pi / 192) * np.outer(np.arange(256), frequencies)) / 16
    return np.minimum(9.0, np.mean(abs(signal @ basis) ** 2, axis=0))


def mapped(packet, row, word):
    """Check the four mutually exclusive alignment likelihoods in float64."""
    states = unpack(packet).states
    weight = np.array([s.weight for s in states], dtype=float)
    weight = np.exp(np.maximum(-40, 0.62 * (weight - weight.max())))
    weight /= weight.sum()
    values = np.stack([s.ll for s in states]).astype(float)
    reference = np.log(np.mean(np.exp(values), axis=2))
    score = (values[:, np.arange(63), word] - reference).sum(axis=1) + np.log(weight)
    evidence = float(np.logaddexp.reduce(score))
    check(abs(row["evidence"] - evidence) < 0.0001, "map evidence differs")
    check(np.allclose(np.exp(score - evidence), row["posterior"], atol=0.0001), "map weights")
    chosen = values[int(np.argmax(row["posterior"]))]
    return np.minimum(9.0, (chosen - chosen.min(axis=1, keepdims=True))[:, word])


def validate_release(packets, result):
    """Diagnostics only. No additional decoder call or replacement candidate."""
    bits = result["bits"]
    work = result["checks"]
    rows = result["stations"]
    check(work["bytes"] == len(packets) * 8192 and work["packets"] == len(rows), "wire cost")
    if bits is None:
        check(
            result["status"] != "recovered"
            and not work["reencoded"]
            and work["crc12"] is None
            and result["text"] is None,
            "inconsistent abstention",
        )
        return
    check(
        result["status"] == "recovered"
        and work["reencoded"]
        and measured(bits, work["crc12"]) == predicted(bits),
        "CRC or reconstruction differs",
    )
    check(
        result["score"] >= 69 and (result["margin"] is None or result["margin"] >= 10),
        "evidence or margin",
    )
    phase = result["format"] == "phase"
    if phase:
        for r in rows:
            vote = min(43.0, math.log(0.18 + 0.82 * math.exp(r["evidence"])))
            check(math.isclose(vote, r["vote"], abs_tol=1e-8), "station contribution")
        check(sum(r["vote"] >= 3 for r in rows) > len(rows) // 2, "no majority")
    score = math.fsum(r["vote" if phase else "evidence"] for r in rows)
    check(abs(result["score"] - score) < 1.0e-6, "station evidence does not sum to score")
    word = fec.reference(bits)
    measure = tones if phase else mapped
    matrices = [measure(p, r, word) for p, r in zip(packets, rows, strict=True)]
    individual = [pairwise_order(x) for x in matrices]
    group = pairwise_order(np.sum(matrices, axis=0))
    gate = result["modulation"]
    check(
        gate["passed"]
        and np.allclose(individual, gate["individual"], atol=0.0001, rtol=0)
        and abs(group - gate["agreement"]) <= 0.0001
        and group >= 5
        and sum(v >= 1.5 for v in individual) == gate["support"] >= 2,
        "independent tone-order calculation differs",
    )
    check_deletions(matrices, word, result["diversity"], result.get("frequency_loss"))


def unique_pairs(items):
    out = dict(items)
    check(len(out) == len(items), "duplicate fields in decision")
    return out


def compare(actual, claim, path="decision"):
    """Report the first discrepancy by field path without printing private values."""
    message = "packet replay differs at " + path
    if isinstance(actual, dict):
        check(isinstance(claim, dict) and claim.keys() == actual.keys(), message)
        for key, value in actual.items():
            compare(value, claim[key], path + "." + key)
    elif isinstance(actual, (list, tuple)):
        check(isinstance(claim, list) and len(claim) == len(actual), message)
        for i, value in enumerate(actual):
            compare(value, claim[i], f"{path}[{i}]")
    elif isinstance(actual, float):
        # The browser's JSON exporter writes exact integers without a .0 suffix.
        check(type(claim) in (int, float) and actual == claim, message)
    else:
        check(type(claim) is type(actual) and claim == actual, message)


def audit(folder, files):
    from .score import boundary

    for lock in ("freeze.json", "field.json", "interference.json", "diversity.json"):
        source(lock)
    if not files:
        subdir = Path(folder) / "packets"
        files = sorted(p for p in subdir.iterdir() if p.suffix in (".phq", ".plx"))
    packets = load_packets(files)
    boundary()
    result = record(packets)
    boundary()
    validate_release(packets, result)
    # The claim stays unopened until every search and consistency check finishes.
    path = Path(folder) / "decision.json"
    check(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= 1000000, "bad claim"
    )
    raw = path.read_bytes()
    claim = json.loads(raw, object_pairs_hook=unique_pairs)
    check(isinstance(claim, dict), "decision must be an object")
    if "simulation" in claim:
        check(
            all(
                p[:4] == b"PHQ1" and p[24:32] == hashlib.sha256(b"simulation").digest()[:8]
                for p in packets
            )
            and isinstance(claim.pop("simulation"), str)
            and isinstance(claim.pop("simulation_check", None), str),
            "invalid demo fields",
        )
        result["text"] = None
        print("Demo annotations excluded. The generated answer is outside this check.")
    compare(json.loads(json.dumps(result, allow_nan=False)), claim)
    print(f"Packet-only replay matched '{result['status']}' using {len(packets)} packets.")
    if result["bits"]:
        print(
            "CRC, reconstructed symbols, station contributions, tone order and deletion radius agree."
        )
    print("Decision file SHA-256", hashlib.sha256(raw).hexdigest())
    print("This check cannot authenticate a radio or locate a transmitter.")
    return packets, result
