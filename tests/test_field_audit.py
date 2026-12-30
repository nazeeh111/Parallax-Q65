"""An independent consumer checks the evidence without seeing the claim first."""

import json
from copy import deepcopy

import numpy as np
import pytest

from field import audit
from field.receiver import encode
from interference.order import contrast
from parallax.inject import add_signal, complex_normal, message
from parallax.samples import Block, N


def test_order_from_swaps_equals_projection_with_erasures_and_repeated_tones():
    rng = np.random.default_rng(427)
    for n in (2, 7, 63):
        a = rng.normal(size=(n, n))[:, rng.integers(n, size=n)]
        a[1] = 0
        assert audit.pairwise_order(a) == pytest.approx(contrast(a), abs=1e-10)
        assert audit.pairwise_order(np.tile(a[:, :1], (1, n))) == 0


@pytest.mark.parametrize("kind", ["maps", "phase"])
def test_verify_measured_order_without_search_fft(kind):
    rng = np.random.default_rng(8671)
    word = message(rng)
    packets = []
    for i in range(3):
        raw = complex_normal(rng, (1 + i % 2, N)).astype("c8")
        raw[:, 1600 + 128 * i : 2900 + 128 * i] = 0
        event = add_signal(Block(raw), word, -23.0, rng, -1 / 3, 1.125, -0.006)
        packets.append(encode(event, "", event.tag, kind)[0])
    result = audit.record(packets)
    assert result["bits"] == word
    audit.validate_release(packets, result)
    broken = deepcopy(result)
    broken["modulation"]["individual"][1] += 0.02
    with pytest.raises(ValueError, match="independent tone-order"):
        audit.validate_release(packets, broken)
    broken = deepcopy(result)
    broken["diversity"]["radius"] += 1
    with pytest.raises(ValueError, match="radius"):
        audit.validate_release(packets, broken)
    broken = deepcopy(result)
    broken["diversity"]["agreement"] += 1
    with pytest.raises(ValueError, match="frequency deletion"):
        audit.validate_release(packets, broken)
    broken = deepcopy(result)
    broken["checks"]["crc12"][0] ^= 1
    with pytest.raises(ValueError, match="CRC"):
        audit.validate_release(packets, broken)
    broken = deepcopy(result)
    broken["stations"][0]["evidence"] -= 10
    if kind == "phase":
        broken["stations"][0]["vote"] -= 10
    with pytest.raises(ValueError, match="station"):
        audit.validate_release(packets, broken)


def test_packet_processing_precedes_claim_and_extra_fields_cannot_change_it(
    tmp_path, monkeypatch
):
    from field import score

    result = {
        "status": "insufficient support",
        "bits": None,
        "text": None,
        "stations": [{"index": 0}, {"index": 1}],
        "checks": {"bytes": 16384, "packets": 2, "reencoded": False, "crc12": None},
    }
    claim = tmp_path / "decision.json"
    sub = tmp_path / "packets"
    sub.mkdir()
    for i in range(2):
        (sub / f"site{i}.phq").write_bytes(bytes([i]) * 8192)
    # Test collection imports the signal generator. The actual CLI uses a clean process.
    monkeypatch.setattr(score, "boundary", lambda: None)

    def decode_first(packets):
        assert len(packets) == 2
        assert not claim.exists()
        changed = deepcopy(result)
        changed["stations"][1]["index"] = 5
        claim.write_text(json.dumps(changed))
        return result

    monkeypatch.setattr(audit, "record", decode_first)
    with pytest.raises(ValueError, match=r"decision.stations\[1\].index"):
        audit.audit(tmp_path, [])
    with pytest.raises(ValueError, match="duplicate fields"):
        json.loads('{"bits": null, "bits": 3}', object_pairs_hook=audit.unique_pairs)
    with pytest.raises(ValueError, match="differs"):
        audit.compare(result, dict(result, extra=True))
    with pytest.raises(ValueError, match="differs"):
        audit.compare(1, True)
    audit.compare(43.0, 43)
