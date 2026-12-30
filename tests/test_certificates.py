"""Public checker must agree with both independent encoders and reject bit flips."""

from analysis.certificates import measured, multiply, payload, predicted
from parallax import fec
from parallax.challenge import hidden, stream
from parallax.inject import message
from parallax.protocol import Case


def test_certificate_encode_and_corruption():
    for x in [0, 1, 2**77 - 1, 2**76, 2**56 + 36937]:
        b = f"{x:077b}"
        a = predicted(b)
        symbols = list(fec.crc(fec.unpack(b)))
        assert a == measured(b, symbols)
        symbols[1] ^= 1
        assert a != measured(b, symbols)
        assert a != predicted(f"{x ^ 1:077b}")


def test_all_galois_products():
    for a in range(64):
        for b in range(64):
            assert multiply(a, b) == int(fec.MUL[a, b])


def test_separate_public_rng():
    seed = bytes(range(32))
    for j in (0, 3, 27):
        assert payload(seed, "main", j) == hidden(seed, Case("inject", j, -33))
        assert payload(seed, "field", j) == message(stream(seed, "hidden:" + str(j)))


def test_later_label_streams_independent_of_worker_and_outcome():
    from analysis.diversity_audit import words
    from analysis.line_audit import oracle
    from interference.scene import expected as interference
    from resilience.scene import expected as diversity

    seed = bytes(reversed(range(32)))
    for j in range(96):
        assert (
            oracle(seed, j) == interference(seed, "mixed", j) == interference(seed, "outage", j)
        )
    for j, w in enumerate(words(seed)):
        assert (
            w
            == diversity(seed, "clean", j)
            == diversity(seed, "mixed", j)
            == diversity(seed, "outage", j)
        )
        assert diversity(seed, "flutter", j) is None
