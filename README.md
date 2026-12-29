# CDXML-OM

English | [简体中文](README.zh-CN.md) · [Documentation](docs/index.md) · [Examples](docs/examples.md) · [Changes](CHANGELOG.md)

[![Python ≥3.11](https://img.shields.io/badge/Python-%E2%89%A53.11-blue)](pyproject.toml) [![MIT License](https://img.shields.io/badge/License-MIT-blue)](LICENSE) [![Typed package](https://img.shields.io/badge/Typing-py.typed-blue)](src/cdxml_om/py.typed) [![Runtime dependencies](https://img.shields.io/badge/Runtime-lxml%20%2B%20optional%20RDKit-blue)](pyproject.toml)

Create and edit ChemDraw drawings in Python. Draw on a blank page, reuse a
ChemDraw style sheet, or open an existing CDXML file. Save an editable `.cdxml`
and render the same drawing to SVG without installing ChemDraw.

![Aspirin, lactic acid and caffeine above an esterification reaction](docs/assets/teal.svg)

[Reproduce this drawing](examples/rdkit_drawing/draw.py) with an RDKit molecule,
SMILES, a MOL block and a mapped reaction. The [style sheet](docs/stylesheets.md)
sets the bond lengths, colors and fonts.

## Install from a checkout

Run these commands in the repository root with Python 3.11 or later. The core
package uses `lxml`. Add RDKit for the molecular input methods and structure cleanup.

| Environment | Core | With RDKit |
| --- | --- | --- |
| pip | `python -m pip install -e .` | `python -m pip install -e '.[rdkit]'` |
| uv | `uv sync --locked` | `uv sync --locked --extra rdkit` |

With uv, run the scripts using `uv run --no-sync python`. To generate the drawing
above, run `uv run --locked --extra rdkit python examples/rdkit_drawing/draw.py`
and open `build/rdkit-drawing/teal.svg`.

## Draw a reaction energy profile

This example needs only the core package. The origin is at the top left.
Coordinates increase to the right and down, in centimeters by default.
The labels show illustrative energies. You choose the positions.

```python
from cdxml_om.canvas import Canvas

board = Canvas()
page = board.add_page(width=12, height=5)
profile = page.energy_profile(width=1.4)
start = profile.level(at=(1.5, 3))
peak = profile.level(at=(6, 1.2), color="#036e6e")
end = profile.level(at=(10.5, 4))
profile.path(start, peak, end)
for level, label in [(start, "A  0.0"), (peak, "TS  +18.0"), (end, "B  −10.0")]:
    level.text(label, at=(0, -0.3), align="center")

drawing = board.layout()
drawing.save("profile.cdxml")
drawing.save("profile.svg")
```

Open `profile.svg` to inspect the result. `layout()` gives both exports the same
snapshot. For a complete diagram with branches, molecules and a ChemDraw reference,
see the [S31 walkthrough](docs/canvas.md).

## Edit the saved file

Reopen the same page in millimeters and move the transition state 5 mm to the
right. The label and both connecting segments follow it.

```python
from cdxml_om.canvas import Canvas, EnergyProfile

board = Canvas.from_file("profile.cdxml", unit="mm")
profile = board.find(EnergyProfile)[0]
peak = profile.paths[0].levels[1]
peak.translate(5, 0)
board.save("edited.cdxml")
board.save("edited.svg")
```

| Before · TS at 60 mm | After · TS at 65 mm |
| --- | --- |
| ![Three levels, peak in the middle](docs/assets/profile.svg) | ![Only the peak and its attached label and lines move](docs/assets/edited.svg) |

`Canvas.from_file` preserves the layout of an existing drawing. Use
[groups and local coordinates](docs/geometry.md) to transform several objects
or a [transaction](docs/canvas.md) to preview and roll back a set of changes.
For an existing file you can also [export SVG from the command line](docs/svg.md).

## Draw a reaction with a ChemDraw style sheet

With RDKit installed, run this from the repository root. A `.cds` file creates
a blank canvas with the sheet's defaults. The reaction method draws the
participants, plus signs, arrow and agent.

```python
from cdxml_om.canvas import Canvas

board = Canvas.from_file("examples/rdkit_drawing/journal.cds")
page = board.add_page(width=18, height=5)
step = page.reaction_from_smiles("CC(=O)O.CCO>[H+]>CC(=O)OCC.O", at=(9, 2.5))
board.save("reaction.cdxml")
board.save("reaction.svg")
board.save("exchange.cdxml", flatten_reactions=True)
```

![Acetic acid and ethanol form ethyl acetate and water. The agent sits below the arrow.](docs/assets/reaction.svg)

Keep `reaction.cdxml` to edit the step as a group. Use `exchange.cdxml` for
a ChemDraw resave, particularly when atom mapping matters. The flat copy puts
reaction members on the page.

| Task | Guide |
| --- | --- |
| Start from a molecule, a reaction, SMILES, InChI, MOL or RXN | [RDKit inputs, isotopes and atom mapping](docs/chemistry.md) |
| Check a saved stereocenter or a metal complex | [Wedges, E/Z, axial chirality and coordination](docs/stereochemistry.md) |
| Rearrange existing molecules, reactions or residue sequences | [Cleanup commands and 36 ChemDraw comparisons](docs/cleanup.md) |
| Work with XML fields, IDs or unknown extensions | [Typed object model](docs/user-guide.md) and [XML fidelity](docs/xml-fidelity.md) |

## Compatibility and development

- [ChemDraw 26 sample regression](docs/chemdraw-corpus.md#installed-chemdraw-26-samples)
  builds 36 drawings covering 30 component kinds through two Canvas workflows.
  An offline slider compares ChemDraw's original export with each reopened
  drawing or the project's SVG.
- [ChemDraw round trips](docs/chemdraw-corpus.md) cover 59 files. 58 passed both
  save paths. The remaining file, `mol1`, has crowded labels.
- The [SVG matrix](docs/svg-coverage.md) tracks 85 features against 107 reference
  drawings. Fonts can shift text. [Manual samples](examples/render_samples/README.md)
  let you check a specific installation.
- [Field coverage](docs/coverage.md) measures mappings against a pinned DTD.
  [Compatibility](docs/compatibility.md) explains preservation, program credits
  and validation limits.

See the [architecture](docs/architecture.md), [developer guide](docs/developer-guide.md),
[roadmap](docs/roadmap.md) and [release process](docs/releasing.md).

**Author** Miao-jiong Tang · [mj_t@zju.edu.cn](mailto:mj_t@zju.edu.cn) · [MIT license](LICENSE)

<details>
<summary>Project configuration and test scope</summary>

These badges describe static configuration and recorded evidence.
Check the linked sources for scope and the latest run logs for CI status.

[![Single-source version](https://img.shields.io/badge/Version-single--source%20configuration-1f6feb)](src/cdxml_om/_version.py) [![Strict type checks](https://img.shields.io/badge/Types-Pyright%20%2B%20mypy%20strict-8a2be2)](pyproject.toml) [![Ruff lint and format](https://img.shields.io/badge/Ruff-lint%20%2B%20format%20configured-46a2f1)](pyproject.toml) [![Pytest suite](https://img.shields.io/badge/Tests-pytest%20configured-0a9edc)](tests/)

[![CI and releases configured](https://img.shields.io/badge/CI%20%2B%20release-GitHub%20Actions%20configured-lightgrey)](.github/workflows/release.yml) [![Generated static models](https://img.shields.io/badge/Models-53%20static%20wrappers-2ea44f)](docs/architecture.md) [![CDXML XML model](https://img.shields.io/badge/XML-lxml%20tree%20preservation-00599c)](docs/compatibility.md) [![Bilingual documentation](https://img.shields.io/badge/Docs-English%20%2B%20Simplified%20Chinese-blue)](docs/index.md)

[![Pinned DTD scope](https://img.shields.io/badge/Pinned%20DTD-53%20elements%20%2F%20762%20pairs-2ea44f)](docs/feature-support.md) [![PCDATA and SDK extension scope](https://img.shields.io/badge/PCDATA%20%2B%20SDK-2%2F2%20%2B%2023%2F23%20round--trip-2ea44f)](docs/feature-support.md) [![ChemDraw paired fixtures](https://img.shields.io/badge/ChemDraw%20paired%20fixtures-58%2F59-blue)](docs/chemdraw-corpus.md)

</details>
