"""Offline, data-only report. No server, trackers, fonts or external scripts."""

import json
from pathlib import Path


def report(data):
    rows = data["stations"]
    if len(rows) != data["checks"]["packets"] or len(rows) * 8192 != data["checks"]["bytes"]:
        raise ValueError("inconsistent transfer accounting")
    if any(len(row["slots"]) != 85 or set(row["slots"]) - set("abdp-") for row in rows):
        raise ValueError("invalid tone strip")
    if data["bits"] and abs(sum(r["vote"] for r in rows) - data["score"]) > 1.0e-5:
        raise ValueError("evidence totals disagree")
    source = Path(__file__).with_name("report.html").read_text()
    source = source.replace(
        "/*__BEHAVIOR__*/", Path(__file__).with_name("report.js").read_text()
    )
    # Never splice user-controlled values into markup or executable code.
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return source.replace(
        "__EVIDENCE__", payload.replace("<", r"\u003c").replace("&", r"\u0026")
    )
