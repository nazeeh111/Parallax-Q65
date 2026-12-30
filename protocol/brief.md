# Venus experiment

Build and test a CPU-only distributed Q65-120B receiver on 17 October 2026, UTC
11:51 and 11:58, using only receive IQ from the two CAMRAS EVE catalogues.
The seven eligible dishes are Dwingeloo, Stockert, WSRT, Darnhall, Mark II,
Pickmere and Lovell. Other observatories, message hints, transmitted waveforms,
lookup tables of likely payloads and identification metadata are out of scope.

Test each epoch independently first. One accepted single transmission with no
accepted tuned individual decode is the target. Test repetitions, omission of
Lovell, averaging, power stacking, fixed alignment, and raw central processing
separately. Use an 8192 byte station budget including overhead. Compare several
byte budgets at matched false alarm settings, with uncertainty. Hypotheses
from one capture are alternatives. Do not count a stream twice.

Freeze search, calibration, receiver and decision before scoring. Require the
inferred checksum and an independent re-encoding. Use full-search controls and
hidden randomized messages injected into real noise. Distinguish detection from
message recovery and injection results. Release code, one-command SigMF replay,
a paper, observer credit and per-station evidence. Report any miss or unrun test.
