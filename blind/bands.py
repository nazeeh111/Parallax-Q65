"""Evaluator-only band selection specified before any channel scores are available."""

from dataclasses import replace

from field.commands import plan
from field.sigmf import Pass, _meta, observation_tag, read_station

from .core import require
from .make import assemble, verify_unique


def frequencies(text):
    try:
        values = tuple(int(v) for v in text.split(","))
    except ValueError as e:
        raise ValueError("specify whole Hz, for example --offsets=-800,-500,500,800") from e
    require(
        2 <= len(values) <= 1024 and len(values) % 2 == 0,
        "use an even number of 2 to 1024 blank bands",
    )
    # Each projection uses a 192 Hz complex baseband with tapered edges.
    # Reserve at least 64 Hz of nominal guard and exclude the event itself.
    regions = sorted((*values, 0))
    require(
        all(b - a >= 256 for a, b in zip(regions, regions[1:])),
        "keep each offset at least 256 Hz from zero and every other offset",
    )
    return values


def prepare(folder, reference, offsets, arrival=None, carrier=None):
    groups, tracks = plan(folder, reference, arrival, carrier)
    seen = set()
    for radio, (group, track) in enumerate(zip(groups, tracks, strict=True)):
        streams = [_meta(path) for path in group]
        raw, rate, _, stamp, center = streams[0]
        require(
            sum(x.shape[1] for x, *_ in streams) <= 2
            and all(
                (len(x), fs, t, hz) == (len(raw), rate, stamp, center)
                for x, fs, _, t, hz in streams
            ),
            f"radio {radio + 1} has incompatible feeds",
        )
        # The parent feed can supply multiple trials on disjoint bands.
        # It must not appear at two radios, even with a different tuning.
        verify_unique(seen, observation_tag(group))
        for offset in offsets:
            adjusted = replace(track, tone=track.tone + offset)
            try:
                adjusted.validate(rate, len(raw))
            except ValueError as e:
                raise ValueError(f"radio {radio + 1} at {offset:+d} Hz. {e}") from e
    return groups, tracks


def create(args):
    offsets = frequencies(args.offsets)
    require(-50 <= args.db <= -15, "invalid test level in dB")
    require(args.check or not args.out.exists(), "choose a new challenge directory")
    ref = Pass(args.start, args.tone_hz, args.drift, args.curvature, args.invert)
    groups, tracks = prepare(args.folder, ref, offsets, args.arrival, args.carrier_hz)
    n, m = len(offsets), len(groups)
    print(n, "specified bands from", m, "radios. Each trial transfers", 8192 * m, "bytes.")
    print(
        "All bands use the same recording. Verify that these bands contain no target traffic."
    )
    if args.check:
        print("Tuning and feed checks passed. No trial was written.")
        return

    def measure(source, radio):
        track = tracks[radio]
        return read_station(groups[radio], replace(track, tone=track.tone + offsets[source]))

    assemble(n, m, measure, args.out, args.db, args.pilotless, offsets)
