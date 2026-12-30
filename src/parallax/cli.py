"""Command-line replay and independent station and hub entry points."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .catalog import EPOCHS, IQ, ROOT, SITES, data_path, fetch, paths
from .freeze import check
from .render import display
from .samples import Block


def show(result):
    print("Configuration                       Sync     Accepted payload")
    for key in (
        "0/four4",
        "1/four4",
        "both/four4",
        "0-omit/four4",
        "1-omit/four4",
        "both-omit/four4",
        "0/pair8",
        "1/pair8",
        "both/pair8",
    ):
        row = result["rows"][key]
        group, method = key.split("/")
        label = {"0": "11:51", "1": "11:58", "both": "both"}[group.split("-")[0]]
        name = label + (" without Lovell" if group.endswith("-omit") else "") + " / " + method
        sync = "yes" if row["detection"] else "no"
        word = row.get("word")
        label = (display(word["bits"]) or word["bits"]) if word else "none"
        print(f"{name:<35} {sync:<8} {label}")
    print(
        "Primary network-only candidates:", result["primary_network_only_candidates"] or "none"
    )


def station(args):
    import numpy as np

    from .corpus import check_files
    from .front import DIAL, channelize, predict, valid_times
    from .station import analyze, expanded
    from .wire import pack

    if args.samples is not None:
        b = Block(np.load(args.samples, allow_pickle=False))
    else:
        if not args.site or not args.epoch:
            raise ValueError("give --epoch and --site or a calibrated --samples block")
        iq = args.iq or IQ
        ep, s = args.epoch, args.site
        actual = check_files(iq, ep, s)
        expected = json.loads((ROOT / "protocol/streams.json").read_text())
        if actual != [expected[data_path(m)] for m in paths(ep, s)]:
            raise ValueError("recording digest changed")
        t, c = predict(ep, s)
        feeds = []
        for m in paths(ep, s):
            raw = np.memmap(iq / data_path(m), dtype="<i2", mode="r").reshape(-1, 2)
            y = channelize(raw, t, c, [DIAL])[0]
            y[~valid_times(ep, s)] = 0
            feeds.append(y)
        b = Block(np.stack(feeds))
    obs = analyze(b)
    r = expanded(obs) if args.modes == 4 else obs.report
    packet = pack(r, args.bits, args.modes)
    with args.output.open("xb") as f:
        f.write(packet)
    print(len(packet), "bytes written")


def hub(args):
    from .fusion import receive

    packets = [p.read_bytes() for p in args.packets]
    result = receive(packets)
    report = result.json()
    for name in ("proposed", "listed", "converged"):
        report.pop(name)
    if result.word:
        report["display"] = display(result.word.bits)
    report["status"] = "local evidence gate only; calibrate your deployment"
    print(json.dumps(report, indent=2, allow_nan=False))


def entry():
    parser = argparse.ArgumentParser(
        prog="./replay", description="Parallax-Q65 • offline CPU receiver"
    )
    parser.add_argument(
        "action",
        choices=("archive", "study", "station", "hub", "fetch", "verify", "demo"),
        nargs="?",
        default="archive",
    )
    parser.add_argument("packets", type=Path, nargs="*")
    parser.add_argument(
        "--iq",
        type=Path,
        help="Existing directory with both iq/ and its other/ contents. No network.",
    )
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--site", choices=SITES)
    parser.add_argument("--epoch", choices=EPOCHS)
    parser.add_argument("--samples", type=Path, help="Anonymous 1 or 2 by 23040 complex64 .npy")
    parser.add_argument("--bits", type=int, default=4, choices=(1, 2, 4, 8))
    parser.add_argument("--modes", type=int, default=4, choices=(1, 2, 4))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.action == "station" and args.modes * args.bits > 16:
        parser.error("more than 8192 bytes. Try --modes 2 --bits 8 or --modes 4 --bits 4")
    if args.action == "verify":
        print("Receiver", check()["id"])
        return
    if args.action == "demo":
        demo()
        return
    if args.action == "hub":
        if not args.packets:
            parser.error("at least one packet required")
        return hub(args)
    if args.action == "station":
        if not args.output:
            parser.error("--output is required for station")
        return station(args)
    if args.action == "fetch":
        if args.iq is not None:
            parser.error("fetch writes only to the project cache")
        fetch()
        return
    if args.packets:
        parser.error("unexpected packet arguments")
    from .grade import export
    from .study import replay_single, run

    check()
    if args.iq is None:
        fetch()
    if args.action == "study":
        replica = ROOT / "work/replica"
        run(replica, args.iq or IQ, args.jobs, replica=True)
        export(replica, replica / "results", replica=True)
        print("Results in work/replica/results")
    else:
        root = ROOT / "work/replay"
        result = replay_single(root, args.iq or IQ)
        show(result)
        print("Per-station results in work/replay/archive.json")


def demo():
    """Self-contained smoke test. These are synthetic samples."""
    import numpy as np

    from .fusion import receive
    from .inject import complex_normal, message, scene
    from .samples import N
    from .station import analyze, expanded
    from .wire import pack

    rng = np.random.default_rng(47015)
    b = message(rng)
    frames = [Block(complex_normal(rng, (2, N)).astype("c8")) for _ in range(7)]
    obs = scene(frames, b, -30.0, rng)
    packets = [pack(expanded(analyze(x)), 4, 4) for x in obs]
    result = receive(packets)
    if not result.word or result.word.bits != b:
        raise RuntimeError("synthetic round trip failed")
    print(
        "Synthetic smoke test passed. Seven packets of",
        len(packets[0]),
        "bytes. All 77 bits matched.",
    )
