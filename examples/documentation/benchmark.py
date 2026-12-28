# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib==3.10.9"]
# ///
"""Plot the historical before/after registry reports, without rerunning the timer."""

import json
from io import StringIO
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt

DOCS = Path(__file__).resolve().parents[2] / "docs"


def report(stage):
    source = DOCS / "benchmarks" / f"registry-{stage}.json"
    return json.loads(source.read_text(encoding="utf-8"))["sizes"]


def main():
    reports = [report(stage) for stage in ("before", "after")]
    sizes = sorted(reports[0], key=int)
    assert sizes == sorted(reports[1], key=int)
    panels = [
        ("get_id_seconds", "get(id) × 50"),
        ("reference_resolution_seconds", "Bond × 25"),
        ("references_to_seconds", "references_to()"),
        ("load_seconds", "Load"),
    ]
    mpl.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "cdxml-om-registry"})
    fig, axes = plt.subplots(1, len(panels), sharey=True, figsize=(10.5, 3.8))
    for ax, (key, label) in zip(axes, panels, strict=True):
        for data, name, marker, color in zip(
            reports, ("Before", "After"), ("o", "s"), ("#A94326", "#006B72"), strict=True
        ):
            ax.loglog(
                [int(n) for n in sizes],
                [data[n][key] * 1000 for n in sizes],
                marker=marker,
                color=color,
                label=name,
                lw=2.2,
                ms=6,
            )
        ax.set_title(label, fontsize=12, weight="bold", color="#172F49", pad=10)
        ax.set_xticks([int(n) for n in sizes], [f"{int(n):,}" for n in sizes])
        ax.set_yticks(
            [10**i for i in range(-2, 5)], ["0.01", "0.1", "1", "10", "100", "1,000", "10,000"]
        )
        ax.set_ylim(0.008, 10000)
        ax.set_xlim(600, 83000)
        ax.minorticks_off()
        ax.spines[:].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#D6E1E8", lw=0.8)
        ax.tick_params(length=0, pad=6, colors="#42596C", labelsize=9)
    axes[0].set_ylabel("Time (ms)", labelpad=7)
    fig.supxlabel("Document objects", y=0.04, fontsize=11)
    fig.legend(*axes[0].get_legend_handles_labels(), ncols=2, loc="upper center", frameon=False)
    fig.subplots_adjust(left=0.107, right=0.99, top=0.76, bottom=0.2, wspace=0.15)
    buffer = StringIO()
    fig.savefig(
        buffer,
        format="svg",
        metadata={"Date": None, "Creator": "CDXML-OM", "Title": "Historical registry benchmark"},
    )
    plt.close(fig)
    # Matplotlib separates SVG path commands with a space before each newline.
    output = DOCS / "assets" / "guide" / "registry.svg"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(buffer.getvalue().replace(" \n", "\n"), encoding="utf-8")


if __name__ == "__main__":
    main()
