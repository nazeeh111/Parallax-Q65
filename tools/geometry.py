"""Build receive-only geometric predictions. Uses no capture samples or file descriptions.

PYTHONPATH=... python tools/geometry.py path/to/de421.bsp
The output in protocol/geometry.json is sufficient for replay.
"""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from skyfield.api import load, load_file, wgs84

SITES = {
    "dwingeloo": (52.81210, 6.39639, 25),
    "stockert": (50.56944, 6.72200, 435),
    "wsrt": (52.91474, 6.60334, 20),
    "darnhall": (53.15600, -2.53425, 60),
    "markii": (53.23101, -2.30949, 80),
    "pickmere": (53.28844, -2.44400, 60),
    "lovell": (53.23625, -2.30715, 80),
}
C = 299792.458  # km/s
R = 6051.8  # km
RF = 1299650000.0
TX = {"1151": (51, 22), "1158": (58, 23)}


def norm(r):
    return np.linalg.norm(r, axis=0)


def leg(start, end, t):
    """Ray from a fixed emission event to a moving endpoint, spherical Venus."""
    a = start.at(t)
    dt = np.zeros_like(t.tt)
    for _ in range(5):
        b = end.at(t + dt / 86400)
        r = b.position.km - a.position.km
        dt = (norm(r) - R) / C
    ray = r / norm(r)
    ratio = (C - np.sum(b.velocity.km_per_s * ray, axis=0)) / (
        C - np.sum(a.velocity.km_per_s * ray, axis=0)
    )
    return dt, ratio


def build(bsp):
    eph = load_file(str(bsp))
    ts = load.timescale()
    # IERS finals2000A, 17 Oct 2026. Fit fixed UT1-UTC for the two short epochs.
    ts.delta_t_function = lambda tt: np.full_like(np.array(tt), 69.184 + 0.0377698)
    stations = {name: eph["earth"] + wgs84.latlon(*site) for name, site in SITES.items()}
    venus = eph["venus"]
    geometry = {
        "de421": hashlib.sha256(bsp.read_bytes()).hexdigest(),
        "rf_hz": RF,
        "stations": SITES,
        "epochs": {},
    }
    for tag, (mm, ss) in TX.items():
        dt = np.arange(-6.0, 126.0)
        t0 = ts.utc(2026, 10, 17, 11, mm, ss + dt)
        up, ru = leg(stations["dwingeloo"], venus, t0)
        epoch = {"utc": f"2026-10-17T11:{mm}:{ss}Z", "tracks": {}}
        geometry["epochs"][tag] = epoch
        for name, station in stations.items():
            down, rd = leg(venus, station, t0 + up / 86400)
            delay = up + down
            freq = (ru * rd - 1) * RF
            x = dt + delay - delay[6]
            poly = np.polynomial.polynomial.polyfit(x, freq, 3)
            err = np.max(np.abs(np.polynomial.polynomial.polyval(x, poly) - freq))
            fd = -RF * np.gradient(delay, x, edge_order=2)
            if err > 0.001 or np.max(np.abs(fd - freq)) > 0.2:
                raise ValueError((name, err, np.max(np.abs(fd - freq))))
            epoch["tracks"][name] = {
                "delay_s": round(float(delay[6]), 8),
                "doppler_hz": [float(f"{v:.12g}") for v in poly],
            }
            print(
                tag,
                name,
                round(delay[6], 5),
                round(poly[0], 4),
                round(poly[1], 6),
                round(err, 6),
            )
    return geometry


if __name__ == "__main__":
    result = build(Path(sys.argv[1]).resolve())
    Path("protocol/geometry.json").write_text(json.dumps(result, indent=2) + "\n")
