# Attribution and reuse

## Observations

This project reanalyses the 17 October 2026 Earth–Venus–Earth experiment.
The observations belong to the original teams. We thank the observers,
engineers and volunteers who made and shared these recordings.

* **CAMRAS** provided the Dwingeloo Radio Telescope data and hosts the
  [Earth–Venus–Earth archive](https://data.camras.nl/eve2026/).
  **Astropeiler Stockert** provided the Stockert data. Their
  [receiver recordings](https://data.camras.nl/eve2026/iq/) are published
  under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
* **e-MERLIN** provided Lovell, Mark II, Pickmere and Darnhall. We acknowledge
  the [e-MERLIN team](https://www.e-merlin.ac.uk/summary.html), Jodrell Bank
  Observatory, the University of Manchester and STFC support. Darnhall
  follows the recording filename and the observatory's station name.
* **ASTRON** operates the [Westerbork Synthesis Radio Telescope](https://www.astron.nl/telescopes/).
  We acknowledge ASTRON and the WSRT observers. The WSRT and e-MERLIN
  recordings are in the [additional receiver collection](https://data.camras.nl/eve2026/iq/other/).
  Consult that collection for its own use and acknowledgement terms.

Changes made in this project include numeric header projection, geometric
correction, selection of frequency slices, independent software estimates,
simulated signals added to copies in memory, statistics and figures. We share
our paper, figures, documentation and derived measurement tables under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
This grant applies to our contributions. It does not relicense third-party
recordings. Neither raw observations nor transmitter material are included.
No endorsement by any observatory is implied.

## Code

Parallax-Q65 contributors release the software under the GNU General Public
License, version 3 or later. See [LICENSE](LICENSE). The copyright notices
and license terms of upstream software are retained.

The files under `vendor/q65/` are unmodified sources from the
[WSJT-X Q65 implementation](https://github.com/WSJTX/wsjtx/tree/967c85a6119110788b0df3782cf796485b2cee14/lib/qra/q65)
at revision `967c85a6119110788b0df3782cf796485b2cee14`.
We credit Nico Palermo, Microtelecom Srl and the WSJT-X contributors.
The generator table in `src/parallax/generator.txt` is a transposition of
the encoding matrix in the upstream Q65 encoding modules. The table and
the C accumulator provide independent computational paths for checking an
encoded word. They share the Q65 specification.

NumPy and SciPy are installed separately. The optional geometry builder
uses Skyfield, jplephem, SGP4, certifi and a JPL DE421 ephemeris. The optional
paper build uses ReportLab. See [the reproduction notes](docs/reproduce.md).
