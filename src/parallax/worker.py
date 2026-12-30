"""Scoring subprocess. No catalogue, identity key, evaluation seed, labels or SNR."""

import sys
import time

from .experiment import trial


def evaluate(epochs, omit):
    forbidden = ("parallax.challenge", "parallax.catalog", "parallax.corpus", "parallax.inject")
    if any(name in sys.modules for name in forbidden):
        raise RuntimeError("evaluator or acquisition code present in blinded worker")
    start = time.process_time()
    outputs, details = trial(epochs, omit, True)
    return outputs, details, round(time.process_time() - start, 5)
