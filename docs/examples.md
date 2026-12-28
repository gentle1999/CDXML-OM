# Runnable examples

English | [简体中文](zh-CN/examples.md)

Run the commands from the repository root. These commands write the drawings to
`build/`. You can also choose an output directory. Start with the [README](../README.md)
for installation and short Python examples.

| Goal | Script | Inspect |
| --- | --- | --- |
| Draw Figure S31 on a blank canvas | [draw.py](../examples/feng_s31/draw.py) | `build/feng-s31/FigS31.vector.svg` |
| Move a level with two labels | [edit.py](../examples/feng_s31/edit.py) | `FigS31.edited.cdxml` and `FigS31.edited.svg` in each chosen directory |
| Compare the same drawing in two styles | [draw.py](../examples/rdkit_drawing/draw.py) | `build/rdkit-drawing/teal.svg` and `compact.svg` |
| Read stereochemistry after saving | [stereochemistry.py](../examples/rdkit_drawing/stereochemistry.py) | `build/rdkit-stereo/stereochemistry.cdxml` and printed configurations |
| Compare original, automatic and explicit cleanup | [cleanup.py](../examples/rdkit_drawing/cleanup.py) | `build/cleanup/{original,automatic,manual}.svg` and matching CDXML |

## A complete free-energy diagram

The [Feng S31 example](../examples/feng_s31/README.md) uses [canvas coordinates](canvas.md)
to draw the entire page from a Python script. It includes an offline comparison against
the original ChemDraw PNG. The [editing example](../examples/feng_s31/edit.py)
moves one level and attaches two captions, using the same script on the original and the redraw.

```bash
uv run --locked python examples/feng_s31/draw.py build/feng-s31
uv run --locked python examples/feng_s31/edit.py build/feng-s31/original
uv run --locked python examples/feng_s31/edit.py build/feng-s31/redraw --source build/feng-s31/FigS31.cdxml
```

The scripts use the core package. Inspect `FigS31.vector.svg` for the scalable drawing
and `FigS31.svg` for the reference-sized export. The edit moves a level 2.54 mm
to the right. The other label with the same text below a molecule stays put.

## Molecules, reactions and sequences

```bash
uv run --locked --extra rdkit python examples/rdkit_drawing/draw.py
uv run --locked --extra rdkit python examples/rdkit_drawing/draw.py --stylesheet examples/rdkit_drawing/journal.cds
uv run --locked --extra rdkit python examples/rdkit_drawing/stereochemistry.py
uv run --locked --extra rdkit python examples/rdkit_drawing/cleanup.py
```

The second command reads a [binary ChemDraw style sheet](stylesheets.md)
and writes `custom.cdxml` and `custom.svg`. See [chemical inputs](chemistry.md),
[stereochemistry](stereochemistry.md) and the [cleanup comparison](cleanup.md)
for the corresponding API calls.

Use the locked RDKit version to reproduce the previews. Other versions can
orient a molecule differently, place `HO` to the left of a bond in place of
`OH` on the right, or pick the other alternating bonds in an aromatic ring.

| Drawing style | Coordination perspective |
| --- | --- |
| ![Teal style illustration](assets/teal.svg) | ![Two projections for a cobalt complex](assets/chelates.svg) |

## Reproduce the illustrations

The [preview generator](../examples/documentation/__main__.py) renders the
[chemical drawings](../examples/documentation/drawings.py) and the
[English and Chinese diagrams](../examples/documentation/diagrams.py) with CDXML-OM.
The SVG previews use a white background to keep the lines legible in dark themes.
The first command uses RDKit to rebuild the illustrations in a separate folder.
The second works with the core package alone. Open `build/comparison.html`
to compare the [archived ChemDraw PNGs](../tests/fixtures/svg/README.md) with
fresh SVG renders and their negative controls.

```bash
uv run --locked --extra rdkit python -m examples.documentation --output build/docs-preview
uv run --locked python -m tools.svg_coverage compare --controls -o build/comparison.html
```

The comparison tool keeps existing reports. If `build/comparison.html`
already exists, choose a new filename after `-o`.

Omit `--output build/docs-preview` to update the SVGs in `docs/assets/`.
Run `uv run --locked python -m tools.svg_coverage docs` to rebuild
the [bilingual gallery and scores](svg-coverage.md) from the saved measurements.
Neither command replaces the native reference images.

The [performance chart](performance.md) uses two archived timing reports.
Rebuild just that chart with `uv run --no-project --python 3.11 examples/documentation/benchmark.py`.
The [plotting script](../examples/documentation/benchmark.py) declares its own Matplotlib dependency.

## Interactive notebooks

The notebooks include five inline SVGs. Run them in order or start with the
one you need. All three work without RDKit.

| Notebook | What you see | What you can check |
| --- | --- | --- |
| [01 · Canvas editing](../examples/notebooks/01_core_workflow.ipynb) | Acetone and its caption move together inside a fixed frame. | Preview a move, roll it back, commit it and check the carbonyl bond on reopening. |
| [02 · Reaction and fields](../examples/notebooks/02_document_features.ipynb) | A hydrogenation reaction and a separate four-point spectrum. | Resolve participants and resources, inspect the subscript in H₂ and verify the stored samples. |
| [03 · Validation and preservation](../examples/notebooks/03_validation_and_preservation.ipynb) | Sodium and chloride ions after a charge correction. | Find the hidden extension in the XML, inspect validation findings and check entity handling. |

## Install and run

From a repository checkout, install the optional notebook tools:

```bash
uv sync --locked --extra notebooks
```

Execute copies into a fresh directory without changing the checked-in
notebooks:

```bash
notebook_output="$(mktemp -d "${TMPDIR:-/tmp}/cdxml-om-notebooks.XXXXXX")"
uv run --no-sync python -m tools.run_notebooks --output-dir "$notebook_output"
```

To repeat the CI check locally, run the following command. For inline SVGs
the comparison ignores source IDs and the package version in the program
credit. The saved images retain both. Text, geometry, colors and SVG
references still take part in the comparison.

```bash
uv run --no-sync python -m tools.run_notebooks --check
```

After reviewing an intentional notebook change, refresh committed outputs with
`uv run --no-sync python -m tools.run_notebooks --update`. The runner executes
all notebooks before it begins updating source files, and replaces each file
atomically; a filesystem error during the later multi-file update can still
leave some files updated. Output-copy mode never overwrites existing paths.

The runner uses a temporary kernel specification bound to the current Python
interpreter and a fresh temporary working directory for each notebook. This
keeps relative example files out of the checkout; it is not a security sandbox
for Python code. Treat notebooks as trusted code, and do not execute an
unreviewed notebook merely because it is in a repository. For interactive use,
open the files in a Jupyter-capable editor and select the checkout's Python
environment after installing the `notebooks` extra.

## Manual checks

The [seven visual samples](../examples/render_samples/README.md) were
checked at 100% zoom. The revised curve opened without “vector too long”.
One spectrum showed an empty box, the other a trace and ticks. These are
display observations. See the [corpus guide](chemdraw-corpus.md) for the
separate save/reopen checks.
