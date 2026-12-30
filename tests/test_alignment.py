"""End-to-end independent checks of the field search on generated packets."""

import numpy as np
import pytest

from field.array import _evaluate, join
from field.demo import example
from field.packet import send
from parallax.fec import DATA, SYNC


def test_pilotless_out_of_menu_withheld_station_and_reordered_radios():
    observations, truth = example("pilotless", 160)
    packets = [send(b) for b in observations]
    audit = {}
    result = join(packets, audit=audit)
    assert result["status"] == "recovered" and result["bits"] == truth
    assert result["lattice_same"] and not result["fixed_same"] and not result["local_only_same"]
    assert not any(audit["solo_words"]) and all(truth not in w for w in audit["solo_lists"])
    assert all(r["omitted_same"] and r["selected_outside_menu"] for r in result["stations"])
    assert result["checks"]["bytes"] == 7 * 8192
    assert result["checks"]["assignments"] <= 401 * 13276
    for r in result["stations"]:
        slots = np.array(list(r["slots"]))
        assert (slots[SYNC] == "p").all()
        assert set(slots[DATA]) <= set("abd")
        assert 1 / 1024 <= r["witness_p"] <= 1
    reverse = join(packets[::-1])
    assert reverse["bits"] == truth
    assert reverse["score"] == pytest.approx(result["score"], abs=0.01)
    for a, b in zip(result["stations"], reverse["stations"][::-1], strict=True):
        assert a["vote"] == pytest.approx(b["vote"], abs=0.01)


@pytest.mark.parametrize(
    "scene,status",
    [
        ("split", "conflicting messages"),
        ("noise", "insufficient support"),
        ("outlier", "recovered"),
    ],
)
def test_loud_minority_and_blank_inputs(scene, status):
    blocks, truth = example(scene, 160)
    d = join([send(b) for b in blocks])
    assert d["status"] == status
    if scene != "outlier":
        assert d["bits"] is None and d["text"] is None
        assert d["checks"]["crc12"] is None and not d["checks"]["reencoded"]
        assert not any("witness_p" in r for r in d["stations"])
    else:
        assert d["bits"] == truth and d["stations"][0]["other_word"]
        assert d["stations"][0]["omitted_same"]
        assert sum(r["vote"] >= 3 for r in d["stations"]) >= 5


def test_whole_word_mixture_cannot_choose_a_new_lag_for_every_row():
    # Each lag favors the target in a different part of the word. Its
    # integrated value is very different from cherry-picking the best slot.
    x = np.zeros((2, 63, 64))
    x[0, :30, 0] = 1
    x[1, 30:, 0] = 1
    word = "0" * 77
    result = _evaluate([word], [x], [np.array([0.25, 0.75])])[word]
    exact = np.logaddexp(np.log(0.25) + 30, np.log(0.75) + 33)
    assert result["evidence"] == pytest.approx([exact])
    assert result["evidence"][0] <= 33
