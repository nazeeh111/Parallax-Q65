"""Recreate a field experiment case, including all seven raw and compressed solos."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from field.corpus import prepare
from field.dashboard import report
from field.scenes import cases, expected, generate, identity
from field.score import hub, stations
from field.validate import confirm_seed, grade, near, verify
from parallax.catalog import (
    HEADERS,
    IQ,
    ROOT,
    SITES,
    data_path,
    digest,
    fetch_one,
    paths,
    sanitize,
    validate_pair,
)
from parallax.study import pool

from .certificates import measured, predicted
from .verify import check, evidence_root, load


def select(request):
    menu = {identity(k, j): (k, j) for k, j in cases()}
    if not request:
        request = ["faint-000"]
    check(len(request) == len(set(request)), "each trial may be requested once")
    check(all(name in menu for name in request), "unknown field case. See results/field.csv")
    return [(name, *menu[name]) for name in request]


def ensure_inputs(root):
    if root is None:
        root = IQ
        print(
            "Checking 13 eligible 11:58 receiver files. Up to 5.213 GB if missing.", flush=True
        )
        inventory = load(ROOT / "protocol/streams.json")
        for site in SITES:
            for name in paths("1158", site):
                fetch_one(root, name)
                check(sanitize(load(root / name)) == HEADERS[name], "different numeric header")
                key = data_path(name)
                fetch_one(root, key)
                validate_pair(root, name)
                check(digest(root / key) == inventory[key], "different recording")
    prepare(root)


def differences(row, grade):
    """Require an exact match, including all work counts and the packet digest."""
    check(row.keys() == grade.keys(), "published schema differs")
    return sorted(k for k, v in grade.items() if row[k] != ("" if v is None else str(v)))


def station_detail(record, tracks, truth):
    ctx = record["audit"]
    raw = record["raw"]
    rows = []
    for i, r in enumerate(record["result"]["stations"]):
        entry = {"station": i + 1}
        for label, data in (("raw", raw), ("packet", ctx)):
            entry.update(
                {
                    label + "_release": bool(data["solo_words"][i]),
                    label + "_convergence": bool(data["solo_converged"][i]),
                    label + "_target_listed": truth in data["solo_lists"][i] if truth else None,
                }
            )
        entry["local_menu_near"] = near(tracks[i], ctx["local_menus"][i]) if truth else None
        selected = r.get("selected")
        entry["selected_near"] = (
            near(tracks[i], [(selected["offset_s"], selected["frequency_hz"])])
            if truth and selected
            else None
        )
        entry["omission_agrees"] = r.get("omitted_same")
        rows.append(entry)
    return rows


def solve(local, remote, seed, kind, index):
    frames, tracks = generate(seed, kind, index)
    packets, raw, _ = local.submit(stations, frames).result()
    # A fresh process runs the complete hub without paths, labels, raw
    # samples, generator state or the decision against which it will be compared.
    result, ctx, receipt, _ = remote.submit(hub, packets).result()
    record = {"result": result, "audit": ctx, "raw": raw, "packet_digest": receipt}
    return record, packets, tracks


def inspect_case(root, name, kind, j, seed, observation):
    record, packets, tracks = observation
    info = grade(record, kind, j, seed)
    truth = expected(seed, kind, j)
    with (root / "field.csv").open(newline="") as stream:
        written = [r for r in csv.DictReader(stream) if r["case"] == name]
    check(len(written) == 1, "missing or repeated published case")
    mismatch = differences(written[0], info)
    result = record["result"]
    word = result["bits"]
    check(
        record["packet_digest"] == hashlib.sha256(b"".join(packets)).hexdigest()
        and len(packets) == 7
        and all(len(p) == 8192 for p in packets),
        "packet-only hub input differs",
    )
    if word:
        receipt = measured(word, result["checks"]["crc12"])
        check(receipt == predicted(word), "independent reconstruction differs")
        with gzip.open(root / "field-certificates.json.gz", "rt") as stream:
            proofs = json.load(stream)["receipts"]
        if truth and dict(proofs)[name].get(receipt) != ["hub"]:
            mismatch.append("codeword receipt")
    for row, packet in zip(result["stations"], packets, strict=True):
        row["packet_sha256"] = hashlib.sha256(packet).hexdigest()
    details = station_detail(record, tracks, truth)
    # No raw solo alternatives or rejected common payloads are written.
    result.update(
        format="phase",
        text=None,
        replication={
            "case": name,
            "receiver": verify()["id"],
            "comparison": info,
            "station_checks": details,
            "mismatches": mismatch,
        },
    )
    return result


def save(dest, data):
    case = data["replication"]
    folder = dest / case["case"]
    folder.mkdir(mode=0o700, exist_ok=False)
    details = case["station_checks"]
    with (folder / "stations.csv").open("x", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(details[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(details)
    with (folder / "witness.json").open("x") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")
    with (folder / "report.html").open("x") as f:
        f.write(report(data))
    check(load(folder / "witness.json") == data, "case readback failed")
    metrics = case["comparison"]
    print(case["case"], "•", data["status"], "•", metrics["bytes"], "bytes")
    print(
        "Individual releases, full precision",
        metrics["raw_solo"],
        "and packets",
        metrics["packet_solo"],
    )
    if metrics["menu_near"] is not None:
        print(
            "Radios with a local pilot solution near the injected track",
            metrics["menu_near"],
            "of 7",
        )
        print(
            "Exact word",
            bool(metrics["exact"]),
            "• Strict network only",
            bool(metrics["strict_network_only"]),
        )
    else:
        print("No common target. Any common release is an error.")
    print("Report", folder / "report.html", flush=True)
    if case["mismatches"]:
        print("Difference in", ", ".join(case["mismatches"]), file=sys.stderr)
    else:
        print(
            "All", len(metrics), "ledger fields matched, including the packet hash.", flush=True
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__, prog="./witness")
    parser.add_argument("cases", nargs="*", help="IDs in results/field.csv, default faint-000")
    parser.add_argument(
        "--iq", type=Path, help="offline SigMF cache. Otherwise fetch missing receiver files"
    )
    parser.add_argument("-o", "--out", type=Path, help="new private output directory")
    parser.add_argument(
        "--subsets",
        action="store_true",
        help="after one exact recovery, replay all smaller groups of radios",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        choices=range(1, 9),
        default=2,
        help="CPU workers for --subsets (default 2)",
    )
    args = parser.parse_args()
    try:
        todo = select(args.cases)
        check(not args.subsets or len(todo) == 1, "choose one case for --subsets")
        when = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        dest = (args.out or ROOT / "work/witness" / when).resolve()
        check(not dest.exists(), "choose a new output directory")
        root = ROOT / "results"
        pin = verify()
        seed = bytes.fromhex(load(root / "field-reveal.json")["seed"])
        confirm_seed(seed, pin)
        sealed = evidence_root(root, field=True)
        check(all(n in sealed for n, _, _ in todo), "case missing from seal")
        print(
            "Public replication in recorded noise. Test words are simulated. No Venus search.",
            flush=True,
        )
        ensure_inputs(args.iq)
        dest.mkdir(parents=True, mode=0o700)
        (dest / ".gitignore").write_text("*\n")
        mismatches = []
        with pool(1) as local, pool(args.jobs if args.subsets else 1) as remote:
            for name, kind, j in todo:
                print("Replaying", name, flush=True)
                obs = solve(local, remote, seed, kind, j)
                result = inspect_case(root, name, kind, j, seed, obs)
                save(dest, result)
                if result["replication"]["mismatches"]:
                    mismatches.append(name)
                elif args.subsets:
                    from .subsets import save as save_groups
                    from .subsets import study

                    check(
                        result["replication"]["comparison"]["exact"],
                        "no exact full-array word to compare. No smaller groups tested",
                    )
                    save_groups(dest / name, study(obs[1], result, remote, historical=True))
        check(not mismatches, "not an exact replication for " + ", ".join(mismatches))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.exit(1, "Replication stopped. " + str(exc) + "\n")
