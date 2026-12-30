# Two application packets

One packet represents one physical observation of a 120 s slot. Lengths
below include all application metadata. Lower transport layers, encryption,
authentication and routing are outside this measurement. Each mode is a
complete one-way transfer. The two formats are separate experiments.
Never feed both versions of one observation to the same inference.

The experiment ledgers and portable challenge manifests also contain
digests, case numbers and audit records. These are evaluation overhead
outside the station packet. A production hub invocation reads its packets
alone. It does not need those records, the original IQ or the sender’s
filter coefficients to decide.

All multibyte integers and IEEE-754 binary32 fields are little endian.
Reserved bytes are zero. The CRC-32 in each format is the zlib CRC over
the complete packet with those four bytes set to zero. A feed fingerprint
uses the first eight bytes of SHA-256, solely for accidental duplicates.
Sort two fingerprints in byte order. For a single feed the final eight
bytes are zero. Do not infer trust, provenance or independence from a hash.

## PLX2 · Likelihoods

The [reference codec](../src/parallax/wire.py) uses a 128-byte header.
The archive study fingerprints anonymous, corrected complex64 streams
in little-endian order. When using `./listen` on local SigMF, both formats
fingerprint each input feed's original bytes before any correction.
This catches a second copy of the same feed under a different local track.
A hub needs only packet bytes for the numerical combination.

| Bytes | Meaning |
|---|---|
| 0–3 | ASCII PLX2 |
| 4–7 | Version 2, bit depth, mode count, zero |
| 8–23 | Feed fingerprints |
| 24–25 | Intact data and pilot counts at the leading state |
| 26–27 | Reserved |
| 28–123 | Four descriptors of 24 bytes each, unused ones zero |
| 124–127 | CRC-32 |
| 128 onward | One 63 × 64 map per alternative, row major |

A descriptor begins with signed 8-bit lag, frequency and drift indices
and an unsigned width index. Lag is in sixths of a second. Frequency is
in 0.1875 Hz and drift is in 0.1875/56 Hz per second. The five floats are
pilot score, estimated signal power ratio, log weight, feed mixture and
positive quantization scale.

For the multibit maps, the sender subtracts the row minimum, divides by
the scale and clips at one. It takes the square root before uniform
rounding. Pack consecutive symbols in the lowest unused bits of a byte.
The hub squares the normalized integer and multiplies by the scale.
The one-bit format thresholds at 0.24 and restores the high state to
0.285 times the scale. Remove the row maximum on reconstruction. Constant
rows carry zero evidence. The first row represents the first non-pilot slot.
Column zero corresponds to radiated tone 1.

| Maps | Bits per element | Total bytes |
|---:|---:|---:|
| 2 | 1 | 1,136 |
| 2 | 2 | 2,144 |
| 4 | 1 | 2,144 |
| 1 | 8 | 4,160 |
| 2 | 4 | 4,160 |
| 4 | 2 | 4,160 |
| 2 | 8 | 8,192 |
| 4 | 4 | 8,192 |

## PHQ1 · Quantized complex samples

The [field codec](../field/packet.py) transmits a time mask, six local
pilot hints and 15,840 complex time instants in 8,192 bytes. The SigMF
command fingerprints each input feed's original sample bytes before any
retuning. For anonymous baseband blocks in the field trials it uses the
complex64 feed fingerprints.

For a portable `./challenge` exercise only, apply keyed BLAKE2b to each
nonempty eight-byte identifier of the blank channel before injection.
Use the private 32-byte seed as key, eight output bytes and the
personalization string `parallax-feed`. Sort the results and pad a
missing second feed as usual. This avoids publishing a direct fingerprint
of a known blank. The hub compares labels without access to the key.

| Bytes | Meaning |
|---|---|
| 0–3 | ASCII PHQ1 |
| 4–7 | Version 1, transmitted feeds, original feeds, six hints |
| 8–23 | Feed fingerprints |
| 24–31 | First eight bytes of the SHA-256 digest of the UTF-8 event label |
| 32–151 | 960 live ticks in chronological order, least significant bit first |
| 152–199 | Six eight-byte hints |
| 200–267 | Reserved |
| 268–271 | CRC-32 |
| 272–8191 | Two time instants per byte, earlier one in the low nibble |

One tick covers 1/8 s. Each hint stores signed lag, drift and frequency
indices, one zero byte and a float pilot score. The field drift index
is in 0.1875/28 Hz per second. Lag and frequency use the PLX2 units.

With a single transmitted channel, the low two bits of a nibble code
the real component. The remaining two code the imaginary component.
For either component, bit one is the positive sign and bit zero selects
a large magnitude above 0.982 times the pooled scalar RMS. The four
reconstruction levels in integer order are −0.453, −1.51, +0.453, +1.51.
With two feeds, bits 0 through 3 are the positive signs of I and Q for
the first feed, then I and Q for the second. Restore each to ±1. The hub
resamples from 132 to 192 complex samples/s, blanks invalid ticks and
estimates noise scale and polarization again.
