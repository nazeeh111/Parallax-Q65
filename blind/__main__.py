"""Separate evaluator and decoder workflows. The CLI never sends or uploads data."""

import argparse
import sys
from pathlib import Path

from field.options import add_tracking, numeric_options


def main():
    parser = argparse.ArgumentParser(prog="./challenge", description=__doc__)
    sub = parser.add_subparsers(dest="role", required=True)
    p = sub.add_parser(
        "make", help="evaluator creates a balanced challenge from blank SigMF windows"
    )
    p.add_argument(
        "captures",
        type=Path,
        nargs="+",
        help="distinct noise folders with the same station count",
    )
    p.add_argument(
        "--db",
        type=float,
        default=-30.0,
        help="nominal data power in dB relative to 2500 Hz noise",
    )
    p.add_argument("--pilotless", action="store_true")
    p.add_argument("--start", type=float, default=3.0)
    p.add_argument("--tone-hz", type=float, default=-48.0)
    p.add_argument("-o", "--out", required=True, type=Path)
    p = sub.add_parser(
        "bands", help="build blind tests on specified blank bands in one wideband SigMF folder"
    )
    p.add_argument("folder", type=Path)
    add_tracking(p)
    p.add_argument(
        "--offsets",
        required=True,
        help="comma-separated integer offsets in Hz from the predicted carrier. Use --offsets=-800,-500,500,800",
    )
    p.add_argument("--db", type=float, default=-30.0)
    p.add_argument("--pilotless", action="store_true")
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--check", action="store_true", help="check files and tuning without making a trial"
    )
    action.add_argument("-o", "--out", type=Path)
    p = sub.add_parser(
        "practice", help="use four reserved noise bands from a local CAMRAS receiver cache"
    )
    p.add_argument("--iq", type=Path, default=Path(__file__).resolve().parents[1] / "work/iq")
    p.add_argument("--db", type=float, default=-30.0)
    p.add_argument(
        "--with-pilots", action="store_true", help="include the synchronization slots"
    )
    p.add_argument("-o", "--out", type=Path, required=True)
    p = sub.add_parser("solve", help="decoding team processes an anonymous packet set")
    p.add_argument("packets", type=Path)
    p.add_argument("-o", "--out", required=True, type=Path)
    p = sub.add_parser(
        "audit", help="recompute all submitted decisions from packets without the key"
    )
    p.add_argument("packets", type=Path)
    p.add_argument("submitted", type=Path)
    p = sub.add_parser("grade", help="evaluator checks one complete submission")
    p.add_argument("folder", type=Path)
    p.add_argument("submitted", type=Path)
    p.add_argument("-o", "--out", required=True, type=Path)
    args = parser.parse_args(list(numeric_options(sys.argv[1:])))
    if args.role == "make":
        from .make import Pass, build

        build(args.captures, args.out, args.db, args.pilotless, Pass(args.start, args.tone_hz))
    elif args.role == "bands":
        from .bands import create

        create(args)
    elif args.role == "practice":
        from .blanks import practice

        practice(args.iq, args.out, args.db, not args.with_pilots)
    elif args.role == "solve":
        from .solve import solve

        solve(args.packets, args.out)
    elif args.role == "audit":
        from .solve import recheck

        recheck(args.packets, args.submitted)
    else:
        from .grade import grade

        grade(args.folder, args.submitted, args.out)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, IndexError, OSError, OverflowError) as e:
        sys.exit("Challenge stopped. " + str(e))
