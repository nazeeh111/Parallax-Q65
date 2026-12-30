"""Shared tracking options. No input data or signal generator."""


def numeric_options(argv):
    """argparse can mistake a negative scientific literal for another flag."""
    floats = {"--carrier-hz", "--tone-hz", "--start", "--drift", "--curvature", "--db"}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--offsets" and i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            yield arg + "=" + argv[i + 1]
            i += 2
            continue
        if arg in floats and i + 1 < len(argv) and argv[i + 1].startswith("-"):
            try:
                float(argv[i + 1])
            except ValueError:
                pass
            else:
                yield arg + "=" + argv[i + 1]
                i += 2
                continue
        yield arg
        i += 1


def add_tracking(p):
    frequency = p.add_mutually_exclusive_group()
    frequency.add_argument(
        "--carrier-hz",
        type=float,
        help="predicted received sync RF in Hz, using each local core:frequency",
    )
    frequency.add_argument(
        "--tone-hz",
        type=float,
        default=-48.0,
        help="expected sync in Hz above recorded center at nominal start",
    )
    timing = p.add_mutually_exclusive_group()
    timing.add_argument(
        "--arrival", help="nominal received UTC time of slot one, using core:datetime"
    )
    timing.add_argument(
        "--start",
        type=float,
        default=3.0,
        help="seconds from first sample to nominal first pilot",
    )
    p.add_argument(
        "--drift", type=float, default=0.0, help="expected Hz per second at first pilot"
    )
    p.add_argument(
        "--curvature",
        type=float,
        default=0.0,
        help="frequency second derivative in Hz/s squared",
    )
    p.add_argument(
        "--invert", action="store_true", help="conjugate IQ before applying the track"
    )
