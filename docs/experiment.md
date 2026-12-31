# What happens when you unplug a telescope?

Seven radios recorded noise. We added one simulated Q65 message, with
all 22 synchronization tones missing. Each radio sent 8,192 bytes.
None recovered the word alone. Together they recovered all 77 bits.

**Try it yourself.** Select [subsets.html](subsets.html), use GitHub’s
**Download raw file** button and open the saved file in your browser.
If you cloned the repository, open `docs/subsets.html` directly.
Everything runs offline. Choose **Try a reversal**, then **Add radio 05**.

![The local frequency peaks for trial faint-000 differ by up to 17.625 Hz. With all seven radios, the common fit is +3 Hz.](array.svg)

## Can adding a radio make things worse?

Take the same observation and keep only radios 02, 03 and 07. The score must
reach 69. The receiver also checks the lead over the next candidate, station
support, competing words, the checksum and independent re-encoding.

| Radios connected | Data | Verified candidates | Top score | Decision |
|---|---:|---:|---:|---|
| 02, 03, 07 | 24 KiB | 273 | 78.64 | All 77 bits match |
| 02, 03, **05**, 07 | 32 KiB | 345 | 65.74 | No release |
| All seven | 56 KiB | 617 | 129.14 | All 77 bits match |

<details>
<summary><strong>Could a negative vote from radio 05 explain the drop?</strong></summary>

No. The score contribution of a radio is bounded below by the natural
logarithm of 0.18, about −1.715. If the original word and the other three
radios’ contributions stayed fixed, its score would still be at least
76.92. Even the best candidate in the four-radio run scored only 65.74.

The hub estimates timing and frequency again for each group. The old
word must have dropped out of the candidate set or lost support from
the original radios, or both. The released scores alone cannot distinguish
those mechanisms. See the [score calculation](../field/array.py) and
[original protocol](../protocol/field.md).

</details>

## How many radios did it take?

| Active radios | Groups with the right word | Groups with no release |
|---:|---:|---:|
| 1 | 0 of 7 | 7 |
| 2 | 0 of 21 | 21 |
| 3 | 6 of 35 | 29 |
| 4 | 21 of 35 | 14 |
| 5 | 20 of 21 | 1 |
| 6 | 7 of 7 | 0 |
| 7 | 1 of 1 | 0 |

The six working trios were **236, 246, 346, 237, 347 and 467**. Read 236
as radios 02, 03 and 06. Radio numbers follow the anonymous packet order.
Every six-radio group worked, but losing 03 and 04 together broke the
recovery. No group released a different word.

There are 441 ways to add one radio to a nonempty group of these seven.
Only the change from 237 to 2357 turned a match into a refusal. This is
a property of one simulated transmission and this receiver. The groups
overlap heavily. They cannot be treated as independent trials, used to
rank the observatories or counted as additional blind recoveries.

## Rebuild the experiment

```sh
./witness faint-000 --subsets --jobs 4
```

This command uses the published random seed and 13 receiver recordings
from 11:58 UTC, up to 5.213 GB on the first run. For a local cache add
`--iq /absolute/path/to/iq`. The original seven-radio search must reproduce
all 43 fields of [faint-000](../results/field.csv) before the follow-up starts.

The seven singleton results come from the individual packet searches.
The full array supplies the reference. The remaining 119 groups run the
complete [second-study receiver](../field/score.py) on just their own packets.
The workers receive no reference word. The parent compares independently
checked codeword digests after each search. Even a successful subgroup cannot
change the original verdict. The first study’s [Venus result](../results/archive.json)
remains a miss.

The [interactive report](subsets.html) contains the measured decisions.
Use **Export data** to obtain the complete JSON or compare the `subsets.json`
written by the command. The integer `mask` adds powers of two for the
participating radios. For example, radios 02, 03 and 07 give 2 + 4 + 64 = 70.
For the figure, amber marks the strongest local pilot peak, turquoise
marks the final fit, and bright squares mark binary ones, read across each row.

## Test your own array

```sh
./listen run captures -o observation
./listen subsets observation --jobs 4
```

The [field command](field.md) uses the current interference safeguards.
It first replays the full decision from its packets and checks it against
the saved result. Only an accepted waveform result can proceed. The field
report compares each smaller group with the full array. For real traffic,
agreement cannot establish that the original word is correct.

[Download the share graphic](parallax-q65.png) · [Read the paper](../paper/Parallax-Q65.pdf) ·
[Credits and reuse](../NOTICE.md) · [Back to Parallax-Q65](../README.md)
