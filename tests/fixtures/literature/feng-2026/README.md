# ChemDraw free-energy diagrams from Feng et al.

Figures [S27](FigS27.cdxml) and [S31](FigS31.cdxml) come from the
[supporting information](https://pmc-oa-opendata.s3.amazonaws.com/PMC13245597.1/ANIE-65-e4646822-s001.docx)
for Bin Feng, Guorong Li, Yafei Gao, Nobuyuki Yamamoto, Maren Pink, Qian Peng
and Jeremy M. Smith, [Hydrogen Isotope Exchange in Pyridine Catalyzed by an
Iron(II) Imido Complex: Counterion‐Directed Regioselectivity](https://doi.org/10.1002/anie.4646822),
*Angewandte Chemie International Edition* **65** (2026), e4646822.

© 2026 The Authors. Published by Wiley-VCH GmbH. Both drawings, their
CDXML conversions and the PNG previews are distributed under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
Keep this attribution and the conversion details with the files. The
repository's MIT license covers the test code separately.

## Source and conversion

On 2026-12-23 we located each drawing by its figure caption in
`word/document.xml` and followed the relationship in
`word/_rels/document.xml.rels` to the OLE object in `word/embeddings/`.
The hashes below identify its original binary ChemDraw `CONTENTS` stream.

| Figure | Relationship | OLE object | Original CDX SHA-256 |
| --- | --- | --- | --- |
| S27 | rId70 | oleObject16.bin | `37936d44195f63512ac7b0839beb4c92f52998f22c61d242632924e68de56d2a` |
| S31 | rId78 | oleObject20.bin | `b74f25b20c5cdf71dc3bfd7d8c781cbd07c0263d5eb0ee089671a6e0360ab0cb` |

We removed the original document path from the CDX `Name` metadata and
saved each drawing as CDXML with ChemDraw 25.5.0.5789 on Windows x64.
The exports retain the application warnings and CRLF line endings.
ChemDraw produced the [S27 PNG](FigS27.png) and [S31 PNG](FigS31.png)
from preview copies with single-sheet print settings. The CDXML fixtures
retain the original print settings. The [SVG matrix](../../../../docs/svg-coverage.md)
compares the full drawings at the pixel dimensions of these previews.
The [regression tests](../../../roundtrip/test_feng_energy_diagrams.py)
pin the exported bytes separately and compare the XML structure after
serialization. Run them from the repository root with
`python -m pytest -q tests/roundtrip/test_feng_energy_diagrams.py`.

These literature fixtures are independent of the paired ChemDraw
[application evidence](../../chemdraw/application-evidence.json).
The checks concern document structure and editing. They do not establish
the chemical validity of the structures or the calculated energies.
