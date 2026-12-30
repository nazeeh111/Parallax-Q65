"""One directory, one time slot, one decision. All processing is local."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .audit import audit, load_packets, record
from .options import add_tracking, numeric_options
from .receiver import encode
from .sigmf import (
    Pass,
    _meta,
    arrival_time,
    discover,
    observation_tag,
    read_station,
    resolve_track,
)

ROOT = Path(__file__).resolve().parents[1]


def default_dir():
    return ROOT / "work/listen" / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")


def create_dir(dest):
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("output directory is not empty, choose a new directory")
    dest.mkdir(parents=True, exist_ok=True)


def write_packet(files, settings, event, output, format_name="phase"):
    if output.exists():
        raise ValueError("packet already exists")
    b = read_station(files, settings)
    packet, removed = encode(b, event, observation_tag(files), format_name)
    if removed:
        print("Filtered persistent narrowband interference before packing", output.name)
    with output.open("xb") as f:
        f.write(packet)
    if output.read_bytes() != packet:
        raise OSError("packet failed readback")
    return packet


def save(data, dest, scenario=None):
    from .dashboard import report

    if scenario is not None:
        data["simulation"] = scenario
        data["text"] = None
    raw = json.dumps(data, indent=2, allow_nan=False) + "\n"
    with (dest / "decision.json").open("x") as f:
        f.write(raw)
    if data["format"] == "phase":
        with (dest / "report.html").open("x") as f:
            f.write(report(data))
    if scenario:
        print("Simulated input •", scenario, "•", data["simulation_check"])
    if data["format"] == "maps":
        print(
            "Map mode cannot rule out competing messages. "
            "It released a word in 13 of 32 split-array controls. "
            "Use waveform packets when stations might disagree.",
            file=sys.stderr,
        )
    print("Decision:", data["status"])
    if data["format"] == "phase":
        print(
            "Packet solo decodes:",
            sum(r["solo"] for r in data["stations"]),
            "of",
            len(data["stations"]),
        )
    if data["bits"]:
        print("Payload:", data["text"] or data["bits"])
        if data["format"] == "phase":
            print(
                "Matching reduced-array decodes:",
                sum(r["omitted_same"] for r in data["stations"]),
                "of",
                len(data["stations"]),
            )
    print(
        "Array:",
        len(data["stations"]),
        "stations,",
        data["checks"]["bytes"],
        "application bytes",
    )
    if data.get("modulation"):
        gate = data["modulation"]
        print(
            "Tone-order check:",
            "passed" if gate["passed"] else "withheld",
            "with",
            gate["support"],
            "supporting radios",
        )
    if data.get("diversity"):
        gate = data["diversity"]
        print(
            "Frequency check:",
            "passed" if gate["passed"] else "withheld",
            f"after dropping up to {gate['budget']} tones per radio.",
            f"Maximum tolerated per radio is {gate['radius']}.",
        )
    if data["format"] == "phase":
        print("Report:", dest / "report.html")
    print("Machine-readable evidence:", dest / "decision.json")


def plan(folder, tracking, arrival=None, carrier=None):
    groups = discover(folder)
    tracks = [resolve_track(g, tracking, arrival, carrier) for g in groups]
    arrivals = [arrival_time(g, t) for g, t in zip(groups, tracks)]
    times = [t for t in arrivals if t is not None]
    if times and max(times) - min(times) > 6:
        raise ValueError(
            "timestamps differ by more than six seconds. Separate events or pack stations individually"
        )
    return groups, tracks


def preview(folder, tracking, arrival=None, carrier=None):
    """Plan the pass from numeric metadata without channelizing any samples."""
    groups, tracks = plan(folder, tracking, arrival, carrier)
    print("Radio     Feeds    Samples/s    Span (s)   Start (s)   Sync (Hz)   Gaps")
    for i, (group, model) in enumerate(zip(groups, tracks)):
        entries = [_meta(path) for path in group]
        channels = sum(item[0].shape[1] for item in entries)
        x, rate, _, stamp, center = entries[0]
        if channels > 2 or any(
            rate != r or len(x) != len(b) or dt != stamp or tune != center
            for b, r, _, dt, tune in entries[1:]
        ):
            raise ValueError(f"radio {i + 1} has incompatible feeds")
        missing = len(set(gap for row in entries for gap in row[2]))
        print(
            f"Radio {i + 1:02d}  {channels:>4}   {rate:>10d}   {len(x) / rate:>9.3f}   {model.start:>9.3f}   {model.tone:>9.3f}   {missing:>4}"
        )
    print(
        "Planned transfer",
        len(groups) * 8192,
        "bytes. Sample integrity and timing lock are checked during reception.",
    )


def pack_group(folder, dest, tracking, event, arrival=None, carrier=None, format_name="phase"):
    groups, tracks = plan(folder, tracking, arrival, carrier)
    ext = "phq" if format_name == "phase" else "plx"
    location = dest / "packets"
    location.mkdir()
    return [
        write_packet(g, tracks[i], event, location / f"radio-{i + 1:02d}.{ext}", format_name)
        for i, g in enumerate(groups)
    ]


def parse(argv=None):
    parser = argparse.ArgumentParser(
        prog="./listen", description="Q65-120B field receiver. One event per run."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("audit", help="recompute an existing decision from packets alone")
    check.add_argument("folder", type=Path, help="directory containing decision.json")
    check.add_argument(
        "files", type=Path, nargs="*", help="original packet order, defaults to folder/packets"
    )
    for cmd, helptext in [
        ("check", "preview the acquisition plan from receiver headers"),
        ("pack", "SigMF to a single 8192-byte station report"),
        ("run", "analyze a directory of simultaneous receiver captures"),
        ("join", "combine matching .phq or four-map .plx packets without the original IQ"),
        ("demo", "generate simulated SigMF and run the full receiver"),
    ]:
        p = sub.add_parser(cmd, help=helptext)
        if cmd != "check":
            p.add_argument(
                "-o",
                "--out",
                type=Path,
                required=cmd == "pack",
                help="new packet path" if cmd == "pack" else "new or empty output directory",
            )
        if cmd in ("run", "pack", "check"):
            if cmd != "check":
                p.add_argument(
                    "--format",
                    choices=("phase", "maps"),
                    default="phase",
                    help="phase preserves a quantized waveform, maps sends four 4-bit tables",
                )
                p.add_argument(
                    "--event",
                    default="",
                    help="shared opaque observation label, never the payload",
                )
            add_tracking(p)
        if cmd in ("run", "check"):
            p.add_argument("folder", type=Path)
        if cmd in ("pack", "join"):
            p.add_argument("files", type=Path, nargs="+")
        if cmd == "demo":
            p.add_argument(
                "scenario",
                nargs="?",
                default="pilotless",
                choices=[
                    "joint",
                    "noise",
                    "split",
                    "outlier",
                    "diversion",
                    "pilotless",
                    "carrier",
                    "jammed",
                    "crowded",
                    "flutter",
                ],
            )
            p.add_argument("--seed", type=int, default=160)
    return parser.parse_args(list(numeric_options(sys.argv[1:] if argv is None else argv)))


def entry():
    args = parse()
    if args.command == "audit":
        return audit(args.folder, args.files)
    if args.command in ("pack", "run", "check"):
        tracking = Pass(args.start, args.tone_hz, args.drift, args.curvature, args.invert)
    if args.command == "check":
        return preview(args.folder, tracking, args.arrival, args.carrier_hz)
    dest = (args.out or default_dir()).resolve()
    if args.command in ("pack", "run") and args.format == "maps" and args.event:
        raise ValueError("map packets do not carry event labels, keep each event separate")
    if args.command == "pack":
        if args.format == "phase" and not args.event.strip():
            raise ValueError("use a nonempty shared event label")
        tracking = resolve_track(args.files, tracking, args.arrival, args.carrier_hz)
        b = write_packet(args.files, tracking, args.event, dest, args.format)
        print(len(b), "bytes written to", dest)
        print("Receipt", hashlib.sha256(b).hexdigest())
        return
    create_dir(dest)
    if args.command == "join":
        packets = load_packets(args.files)
    elif args.command == "run":
        import secrets

        packets = pack_group(
            args.folder,
            dest,
            tracking,
            (args.event or secrets.token_hex(12)) if args.format == "phase" else "",
            args.arrival,
            args.carrier_hz,
            args.format,
        )
    else:
        from .demo import write_example

        expected = write_example(dest / "input", args.scenario, args.seed)
        packets = pack_group(dest / "input", dest, Pass(), "simulation")
    result = record(packets)
    if args.command == "demo":
        # Only compare after the entire packet-only decision has returned.
        if args.scenario in ("split", "noise", "carrier", "flutter"):
            result["simulation_check"] = (
                "withheld" if not result["bits"] else "unexpected release"
            )
        else:
            result["simulation_check"] = (
                "77 of 77 bits"
                if result["bits"] == expected
                else "miss"
                if not result["bits"]
                else "wrong payload"
            )
    save(result, dest, args.scenario if args.command == "demo" else None)


if __name__ == "__main__":
    try:
        entry()
    except (ValueError, OSError, KeyError, TypeError, OverflowError, IndexError) as exc:
        sys.exit("Cannot combine these recordings. " + str(exc))
