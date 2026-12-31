"""Replay every smaller receiver group after a successful, fixed full-array decision."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from .verify import check, load


def members(mask, n):
    return [i for i in range(n) if mask & (1 << i)]


def groups(n):
    check(2 <= n <= 7, "the exhaustive check supports two through seven stations")
    return sorted(range(1, 1 << n), key=lambda m: (m.bit_count(), m))


def refit(packets, historical):
    """Worker input is just the selected packets and the receiver version.

    Never give the receiver the original word, positions of omitted sites, a
    previous score or another group's alignment. No payload is returned here.
    """
    from field.score import boundary, hub

    boundary()
    if historical:
        result = hub(packets)[0]
    else:
        from field.audit import validate_release
        from field.receiver import decode

        result = decode(packets)
        validate_release(packets, result)
    boundary()
    return summary(packets, result)


def summary(packets, result):
    from .certificates import measured, predicted

    work = result["checks"]
    check(work["bytes"] == 8192 * len(packets) and work["packets"] == len(packets), "size")
    word = result["bits"]
    released = word is not None
    check(released == (result["status"] == "recovered") == work["reencoded"], "status")
    receipt = None
    if released:
        receipt = measured(word, work["crc12"])
        check(receipt == predicted(word), "checksum or independently encoded word differs")
    row = {
        "status": result["status"],
        "top_score": round(result["score"], 6) if result["score"] is not None else None,
        "proposals": work["unique_verified_proposals"],
        "calls": work["attempts"],
        "assignments": work["assignments"],
    }
    return row, receipt


def compare_row(row, receipt, reference):
    return dict(
        row,
        outcome="withheld" if receipt is None else "same" if receipt == reference else "other",
    )


def describe(n, rows):
    """Worst-case losses and counterexamples. Never assume monotone reception."""
    check(set(rows) == set(groups(n)), "missing receiver group")
    check(rows[(1 << n) - 1]["outcome"] == "same", "missing reference")
    counts = []
    for size in range(1, n + 1):
        values = [r["outcome"] for m, r in rows.items() if m.bit_count() == size]
        check(len(values) == math.comb(n, size), "incomplete group size")
        counts.append([values.count("same"), len(values)])
    smallest = min(i for i, (k, _) in enumerate(counts, 1) if k)
    losses = n - 1 - max((i for i, (k, t) in enumerate(counts, 1) if k < t), default=0)
    # If even every singleton matches, any n-1 losses are tolerable.
    return counts, smallest, losses


def study(packets, result, executor, historical=False):
    n = len(packets)
    masks = groups(n)
    check(all(len(b) == 8192 and b[:4] == b"PHQ1" for b in packets), "waveform packets only")
    check(result["bits"] is not None, "no full-array recovery to compare")
    stations = result["stations"]
    check(len(stations) == n, "wrong receiver count")
    for i, (station, b) in enumerate(zip(stations, packets, strict=True)):
        check(
            station["index"] == i and station["packet_sha256"] == hashlib.sha256(b).hexdigest(),
            "station order or packet changed",
        )
    top, reference = summary(packets, result)
    rows = {masks[-1]: compare_row(top, reference, reference)}
    # The normal hub ran each of these independent single-packet searches.
    for i, s in enumerate(stations):
        same = s["solo_same"]
        check(not same or s["solo"], "inconsistent individual decision")
        rows[1 << i] = {
            "status": "solo",
            "outcome": "same" if same else "other" if s["solo"] else "withheld",
        }
    futures = {
        m: executor.submit(refit, [packets[i] for i in members(m, n)], historical)
        for m in masks
        if m not in rows
    }
    for k, (m, future) in enumerate(futures.items(), 1):
        rows[m] = compare_row(*future.result(), reference)
        if k % 10 == 0 or k == len(futures):
            print("Recomputed", k, "of", len(futures), "smaller arrays", flush=True)
    counts, smallest, losses = describe(n, rows)
    return {
        "case": result["replication"]["case"] if historical else None,
        "mode": "field study"
        if historical
        else (
            "simulation"
            if packets[0][24:32] == hashlib.sha256(b"simulation").digest()[:8]
            else "field command"
        ),
        "packet_digest": hashlib.sha256(b"".join(packets)).hexdigest(),
        "radios": n,
        "counts": counts,
        "minimum": smallest,
        "losses": losses,
        "rows": [dict(mask=m, **rows[m]) for m in masks],
    }


def save(folder, data):
    html = render(data)
    path = Path(folder) / "subsets.json"
    with path.open("x") as stream:
        json.dump(data, stream, allow_nan=False, indent=2)
        stream.write("\n")
    check(load(path) == data, "group results changed during write")
    for k, (count, total) in enumerate(data["counts"], 1):
        print(
            k,
            "radio •" if k == 1 else "radios •",
            f"{count}/{total}",
            "returned the full-array word",
        )
    print("Smallest matching group", data["minimum"])
    print("Losses tolerated in every combination", data["losses"])
    print("Overlapping groups on a single observation. No new discovery test.")
    print("Group results", path, flush=True)
    output = path.with_suffix(".html")
    with output.open("x") as stream:
        stream.write(html)
    check(output.read_text() == html, "report changed during write")
    print("Open", output, flush=True)


def render(data):
    validate(data)
    template = Path(__file__).with_name("subsets.html").read_text()
    script = Path(__file__).with_name("subsets.js").read_text()
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return template.replace("/*__SCRIPT__*/", script).replace(
        "__DATA__", payload.replace("<", r"\u003c").replace("&", r"\u0026")
    )


def validate(data):
    """Ensure the chart covers every nonempty group and agrees with the rows."""
    n = data["radios"]
    check(type(n) is int and 2 <= n <= 7, "group size")
    check([r["mask"] for r in data["rows"]] == groups(n), "missing or duplicate mask")
    rows = {r["mask"]: r for r in data["rows"]}
    for m, r in rows.items():
        check(r["outcome"] in {"same", "withheld", "other"}, "unknown verdict")
        check((m.bit_count() == 1) == (r["status"] == "solo"), "single radio")
        if m.bit_count() > 1:
            check((r["status"] == "recovered") == (r["outcome"] != "withheld"), "bad verdict")
            check(r["outcome"] == "withheld" or r["top_score"] >= 69, "below threshold")
            check(
                all(
                    type(r[k]) is int and r[k] >= 0
                    for k in ("calls", "proposals", "assignments")
                ),
                "missing search counts",
            )
    check(
        describe(n, rows) == (data["counts"], data["minimum"], data["losses"]),
        "wrong group totals",
    )


def main():
    import argparse
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    from datetime import datetime, timezone

    from field.audit import audit

    parser = argparse.ArgumentParser(
        prog="./listen subsets",
        description=__doc__,
        epilog="Uses only 2 to 7 PHQ1 packets. A failed full-array decision stops this diagnostic.",
    )
    parser.add_argument("folder", type=Path, help="directory containing decision.json")
    parser.add_argument(
        "files", type=Path, nargs="*", help="optional packets in original order"
    )
    parser.add_argument("-o", "--out", type=Path, help="new private directory for the report")
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
    args = parser.parse_args()
    try:
        when = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        dest = (
            args.out or Path(__file__).resolve().parents[1] / "work/subsets" / when
        ).resolve()
        check(not dest.exists(), "choose a new output directory")
        files = args.files or sorted(
            p for p in (args.folder / "packets").iterdir() if p.suffix in (".phq", ".plx")
        )
        groups(len(files))
        packets, result = audit(args.folder, files)
        with ProcessPoolExecutor(
            max_workers=args.jobs, mp_context=multiprocessing.get_context("spawn")
        ) as cpu:
            data = study(packets, result, cpu)
        dest.mkdir(parents=True, mode=0o700)
        (dest / ".gitignore").write_text("*\n")
        save(dest, data)
    except (ValueError, OSError, KeyError, TypeError, OverflowError, IndexError) as exc:
        parser.exit(1, "Subset check stopped. " + str(exc) + "\n")


if __name__ == "__main__":
    main()
