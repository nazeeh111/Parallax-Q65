"""Public, pre-specified trial identities and initial decision rules."""

from __future__ import annotations

from dataclasses import dataclass

from .catalog import SITES
from .corpus import N_CAL, N_INJ, N_MISMATCH, N_NEG

LEVELS = (-36, -34, -33, -32, -31, -30, -29, -28, -26)
NETWORK = ("pair8", "four4", "fixed", "power", "geometry", "central")
RATES = ("mean", "four1", "four2", "pair1", "pair2", "pair4")
GROUPS = ("0", "1", "both", "0-omit", "1-omit", "both-omit")
PRIMARY = ("0/four4", "1/four4")
ALPHA = 0.01
PRIMARY_RATES = ("pair1", "pair2", "four1", "pair4", "four2", "pair8", "four4")
TRIALS = N_CAL + N_NEG + N_INJ * len(LEVELS) + 2 * N_MISMATCH


@dataclass(frozen=True)
class Case:
    kind: str
    index: int
    db: int | None = None

    @property
    def key(self):
        return f"{self.kind}_{self.index:03d}" + ("" if self.db is None else f"_{self.db}")

    @property
    def band(self):
        return (
            self.index
            + {
                "cal": 0,
                "off": N_CAL,
                "inject": N_CAL + N_NEG,
                "uncoded": N_CAL + N_NEG + N_INJ,
                "line": N_CAL + N_NEG + N_INJ,
                "archive": 0,
            }[self.kind]
        )


def cases(kind):
    if kind == "inject":
        for i in range(N_INJ):
            for db in LEVELS:
                yield Case(kind, i, db)
    else:
        n = {
            "cal": N_CAL,
            "off": N_NEG,
            "uncoded": N_MISMATCH,
            "line": N_MISMATCH,
            "archive": 1,
        }[kind]
        for i in range(n):
            yield Case(kind, i)


def families():
    for g in GROUPS:
        for m in NETWORK:
            yield f"{g}/{m}"
        if g in ("0", "1"):
            for m in RATES:
                yield f"{g}/{m}"
            for s in SITES:
                yield f"{g}/solo-{s}"
        if g == "both":
            for s in SITES:
                yield f"{g}/average-{s}"


def exposures(key):
    g, m = key.split("/")
    if m.startswith("solo-"):
        return 1
    if m.startswith("average-"):
        return 2
    return (2 if g.startswith("both") else 1) * (len(SITES) - int(g.endswith("-omit")))


def normalized(key, sync):
    """Pre-fixed transformation for the family-wide pilot max statistic."""
    n = exposures(key)
    return (sync - 3 * n) / n**0.5
