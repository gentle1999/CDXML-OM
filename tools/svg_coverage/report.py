"""Human and machine views of the same verified feature rows."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, replace
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.chemdraw_corpus import REPOSITORY_ROOT
from tools.svg_compare.report import Focus, Negative, Pair, write_report

from .drawings import render
from .evidence import MIN_DROP, MIN_NEAR, Measurements, Pixels
from .features import FEATURES
from .matrix import Matrix, Row, Status
from .regions import REGIONS, regions_for, variants
from .replay import replay, trials
from .samples import Sample, references, samples

_TITLES = {
    "mol": ("Molecules and labels", "分子与标签"),
    "stereo": ("Stereochemistry", "立体化学"),
    "bond": ("Bonds and attachment points", "化学键与连接点"),
    "reaction": ("Reactions", "反应图"),
    "document": ("Layout, graphics and resources", "排版、图形与资源"),
    "advanced": ("Specialist objects", "高级对象"),
    "energy": ("Energy diagrams", "势能面图"),
}
_STATUS = {
    Status.UNSUPPORTED: ("Unsupported", "未实现"),
    Status.IMPLEMENTED: ("Implemented", "已实现"),
    Status.COMPARED: ("Compared", "已对照"),
    Status.DEVIATION: ("Deviation", "存在偏差"),
    Status.PASSED: ("Regression passed", "回归通过"),
}
_START = "<!-- svg-coverage:start -->"
_END = "<!-- svg-coverage:end -->"


def _negatives(sample: Sample, keys: Sequence[str]) -> tuple[Negative, ...]:
    if not keys:
        return ()
    return tuple(
        Negative(control.zh, svg, tuple(keys.index(key) for key in group))
        for control, group, svg in variants(render(sample), keys)
    )


def comparisons(names: Sequence[str], *, controls: bool = False) -> list[Pair]:
    """Live comparisons remain available while the previous measurements are stale."""
    groups = samples()
    available = references(groups)
    unknown = sorted(set(names) - available.keys())
    if unknown:
        raise ValueError(f"no native reference for {', '.join(unknown)}")
    labels = {f.key: f.zh for f in FEATURES}
    titles = {s.name: labels.get(key, "势能面图") for key, group in groups.items() for s in group}
    pairs: list[Pair] = []
    for name in names or sorted(available):
        sample = available[name]
        selected = regions_for(name)
        regions = tuple(
            Focus(labels[key], reg.box, bool(reg.control and reg.control.color))
            for key, reg in selected.items()
        )
        negatives = _negatives(sample, tuple(selected)) if controls else ()
        pairs.append(
            replace(sample.pair(), label=titles[name], regions=regions, controls=negatives)
        )
    return pairs


def _path(path: Path) -> str:
    return path.relative_to(REPOSITORY_ROOT).as_posix()


def compare_layout(names: Sequence[str], output: Path, *, controls: bool) -> None:
    """Bundle live edits from both starting points, using C only as a PNG reference."""
    operations = {
        "node-x": "移动原子",
        "font": "更改字体",
        "text": "追加文字",
        "image-x": "移动图片",
        "color": "更改颜色",
    }
    inputs = trials()
    codes = list(dict.fromkeys(t.target.name for t in inputs))
    unknown = sorted(set(names) - set(codes))
    if unknown:
        raise ValueError(f"expected a C edit reference, got {', '.join(unknown)}")
    pairs: list[Pair] = []
    with TemporaryDirectory() as folder:
        for code in names or codes:
            for trial in inputs:
                if trial.target.name != code:
                    continue
                result = replay(trial)
                original = trial.source == trial.original
                start = "原始文件" if original else trial.source.stem + " 另存文件"
                title = f"{start} · {operations[trial.mode]}"
                name = f"{code}-{'original' if original else 'saved'}"
                source = Path(folder) / f"{name}.cdxml"
                source.write_bytes(result.xml.encode())
                variants: tuple[Negative, ...] = ()
                if controls and result.control != result.svg:
                    variants = (Negative("关闭自动排版后执行相同编辑", result.control, (0,)),)
                elif controls:
                    title += " · 开关排版结果相同"
                whole = Focus("整图", (0, 0, *result.size), trial.mode == "color")
                pairs.append(
                    replace(
                        trial.target.pair(),
                        source=source,
                        name=name,
                        label=title,
                        regions=(whole,),
                        controls=variants,
                    )
                )
        write_report(pairs, output)


def _metrics(p: Pixels, *, local: bool = False) -> dict[str, object]:
    counts = asdict(p)
    if not local:
        del counts["changed"]
    return {**counts, "exact": p.exact, "near": p.near}


def report(matrix: Matrix) -> dict[str, object]:
    scores = matrix.measurements
    counts = Counter(row.status for row in matrix.rows)
    regions: dict[str, object] = {}
    for key, crop in scores.regions.items():
        region = REGIONS[key]
        control = region.control
        regions[key] = {
            "sample": region.sample,
            "box": region.box,
            "pixels": _metrics(crop.actual, local=True),
            "metric": "color" if control and control.color else "foreground",
            "negative": control.en if control else None,
            "control": _metrics(crop.control, local=True) if crop.control else None,
        }
    return {
        "schema_version": 1,
        "chromium": scores.chromium,
        "minimum_near": MIN_NEAR,
        "minimum_drop": MIN_DROP,
        "counts": {status: counts[status] for status in Status},
        "page_summary": {
            "references": len(scores.pages),
            "within_tolerance": sum(not (p.missed or p.extra) for p in scores.pages.values()),
            "identical_foreground": sum(p.exact == 1 for p in scores.pages.values()),
            "pixels": _metrics(scores.page_totals) if scores.pages else None,
        },
        "features": [
            {
                "id": row.feature.key,
                "en": row.feature.en,
                "zh": row.feature.zh,
                "status": row.status,
                "samples": [s.name for s in row.samples],
                "cdxml_xpath": row.feature.cdxml,
                "svg_xpath": row.feature.svg,
                "missing_mark": row.feature.missing or None,
                "region": regions.get(row.feature.key),
            }
            for row in matrix.rows
        ],
        "samples": {
            name: {
                "source": _path(d.sample.source),
                "reference": _path(d.sample.reference) if d.sample.reference else None,
                "issues": [str(issue) for issue in d.result.issues],
                "on_white": d.sample.on_white,
                "page": _metrics(scores.pages[name]) if name in scores.pages else None,
            }
            for name, d in matrix.drawings.items()
        },
    }


def _category(row: Row) -> str:
    return row.feature.key.partition("-")[0]


def _table(*columns: str) -> list[str]:
    return ["| " + " | ".join(columns) + " |", "|" + " --- |" * len(columns)]


def _native_gallery(rows: Sequence[Row], prefix: str, zh: bool) -> list[str]:
    """Give each distinct reference one thumbnail, even when several rows share it."""
    figures: dict[str, str] = {}
    for row in rows:
        title = row.feature.zh if zh else row.feature.en
        for sample in row.samples:
            if sample.reference and sample.name not in figures:
                path = prefix + _path(sample.reference)
                figures[sample.name] = f"![{sample.name} · {title}]({path})"
    if not figures:
        return []
    count = len(figures)
    summary = f"查看 {count} 张 ChemDraw 原图" if zh else f"View {count} ChemDraw reference PNGs"
    lines = ["<details>", f"<summary>{summary}</summary>", ""]
    if _category(rows[0]) == "energy":
        credit = "来源和许可" if zh else "Source and license"
        source = prefix + "tests/fixtures/literature/feng-2026/README.md"
        lines += [f"Feng et al. · © 2026 The Authors · [CC BY 4.0 · {credit}]({source})", ""]
    pairs = [(b, "C" + b[1:]) for b in figures if b.startswith("B") and "C" + b[1:] in figures]
    if pairs:
        lines += _table("B · 零编辑", "C · 受控编辑") if zh else _table("B · No edit", "C · Edited")
        for b, c in pairs:
            lines.append(f"| `{b}`<br>{figures.pop(b)} | `{c}`<br>{figures.pop(c)} |")
        lines.append("")
    singles = list(figures)
    for start in range(0, len(singles), 3):
        group = singles[start : start + 3]
        lines += _table(*(f"`{key}`" for key in group))
        lines += ["| " + " | ".join(figures[key] for key in group) + " |", ""]
    return [*lines, "</details>", ""]


def _page_summary(scores: Measurements, zh: bool) -> list[str]:
    if not scores.pages:
        return []
    pages = scores.pages
    total = scores.page_totals
    exact = sum(p.exact == 1 for p in pages.values())
    outliers = {name: p for name, p in pages.items() if p.missed or p.extra}
    near = len(pages) - len(outliers)
    if zh:
        lines = [
            "## 整图对照",
            "",
            f"{near}/{len(pages)} 张图的前景全部落在 2 像素容差内。"
            f"零容差下完全重合的有 {exact}/{len(pages)} 张。"
            "下表先汇总前景像素数，再计算 F1。每张参考图只计一次。",
            "",
            *_table(
                "原图前景", "SVG 前景", "重合", "超容差漏画", "超容差多画", "零容差 F1", "2 px F1"
            ),
        ]
    else:
        lines = [
            "## Whole pages",
            "",
            f"All foreground pixels fall within two pixels on {near}/{len(pages)} pages. "
            f"The foreground masks match exactly on {exact}/{len(pages)} pages. "
            "The table pools pixel counts across distinct references before calculating F1.",
            "",
            *_table(
                "Original",
                "SVG",
                "Shared",
                "Missed beyond 2 px",
                "Extra beyond 2 px",
                "Exact F1",
                "2 px F1",
            ),
        ]
    lines.append(
        f"| {total.ref:,} | {total.svg:,} | {total.shared:,} | {total.missed:,} | "
        f"{total.extra:,} | {total.exact:.2%} | {total.near:.2%} |"
    )
    if outliers:
        lines += [""] + (
            _table("样例", "超容差漏画", "超容差多画")
            if zh
            else _table("Sample", "Missed beyond 2 px", "Extra beyond 2 px")
        )
        for name, p in sorted(outliers.items(), key=lambda pair: -(pair[1].missed + pair[1].extra)):
            lines.append(f"| {name} | {p.missed:,} | {p.extra:,} |")
    return [*lines, ""]


def _regional_summary(matrix: Matrix, zh: bool) -> str:
    crops = matrix.measurements.regions
    controls = [REGIONS[k].control for k, c in crops.items() if c.control]
    colors = sum(bool(c and c.color) for c in controls)
    shapes = len(controls) - colors
    exact = sum(c.actual.exact == 1 for c in crops.values())
    near = sum(c.actual.near == 1 for c in crops.values())
    if zh:
        return (
            f"共 {len(crops)} 个局部区域。零容差下，{exact} 个区域的前景完全重合。"
            f"容差为 2 像素时，{near} 个区域的 F1 达到 100%。"
            f"负对照中，{shapes} 项检查前景形状，{colors} 项检查颜色。"
        )
    return (
        f"Of {len(crops)} regions, {exact} have identical foreground masks and {near} reach "
        f"100% F1 at two pixels. Negative controls test shape in {shapes} regions "
        f"and color in {colors}."
    )


def markdown(matrix: Matrix, *, zh: bool) -> str:
    scores = matrix.measurements
    counts = Counter(r.status for r in matrix.rows)
    language = int(zh)
    prefix = "../../" if zh else "../"
    total = len(matrix.rows)
    inputs = len(matrix.drawings)
    pages = len(scores.pages)
    lines = [
        (
            f"{total} 项特性，{inputs} 份输入，{pages} 张原生参考图。"
            if zh
            else f"{total} features, {inputs} inputs, {pages} native references."
        ),
        "",
        *_table(*(_STATUS[s][language] for s in Status)),
        "| " + " | ".join(str(counts[s]) for s in Status) + " |",
        "",
        *_page_summary(scores, zh),
        "## 局部对照" if zh else "## Regional comparisons",
        "",
        _regional_summary(matrix, zh),
        "",
        f"Chromium `{scores.chromium}`",
        "",
    ]
    lines += (
        _table("样例", "检查范围", "零容差 F1", "2 px F1", "负对照", "负对照结果")
        if zh
        else _table("Sample", "Check", "Exact F1", "2 px F1", "Negative control", "Result")
    )
    focused = [r for r in matrix.rows if r.feature.key in scores.regions]
    for row in sorted(focused, key=lambda r: scores.regions[r.feature.key].actual.near):
        feature = row.feature
        region = REGIONS[feature.key]
        crop = scores.regions[feature.key]
        label = feature.zh if zh else feature.en
        control = region.control
        edit = result = "—"
        if control and crop.control:
            edit = control.zh if zh else control.en
            result = f"{crop.control.near:.2%}"
            if control.color:
                result = f"RGB {crop.actual.changed} → {crop.control.changed}/{crop.actual.shared}"
        lines.append(
            f"| {region.sample} | {label} | {crop.actual.exact:.2%} | "
            f"{crop.actual.near:.2%} | {edit} | {result} |"
        )

    for category, group in groupby(matrix.rows, key=_category):
        rows = tuple(group)
        lines += ["", f"## {_TITLES[category][language]}", ""]
        lines += _native_gallery(rows, prefix, zh)
        lines += (
            _table("特性", "输入与参考图", "状态", "整图零容差 F1", "整图 2 px F1", "局部 2 px F1")
            if zh
            else _table(
                "Feature", "Files", "Status", "Page exact F1", "Page 2 px F1", "Local 2 px F1"
            )
        )
        for row in rows:
            feature = row.feature
            name = feature.zh if zh else feature.en
            files: list[str] = []
            exact: list[str] = []
            values: list[str] = []
            for sample in row.samples:
                label = "CDXML" if sample.name == feature.key else sample.name
                link = f"[{label}]({prefix}{_path(sample.source)})"
                if sample.reference:
                    link += f" [PNG]({prefix}{_path(sample.reference)})"
                    exact.append(f"{scores.pages[sample.name].exact:.2%}")
                    values.append(f"{scores.pages[sample.name].near:.2%}")
                files.append(link)
            measured = scores.regions.get(feature.key)
            local = f"{REGIONS[feature.key].sample} {measured.actual.near:.2%}" if measured else "—"
            status = _STATUS[row.status][language]
            lines.append(
                f"| {name}<br>`{feature.key}` | {' · '.join(files)} | {status} | "
                f"{' / '.join(exact) or '—'} | {' / '.join(values) or '—'} | {local} |"
            )
    return "\n".join(lines)


def update_docs(matrix: Matrix, *, check: bool) -> None:
    for zh in (False, True):
        directory = REPOSITORY_ROOT / "docs" / ("zh-CN" if zh else "")
        path = directory / "svg-coverage.md"
        text = path.read_text(encoding="utf-8")
        if (
            text.count(_START) != 1
            or text.count(_END) != 1
            or text.index(_END) < text.index(_START)
        ):
            raise ValueError(f"{path}: expected one SVG matrix section")
        updated = (
            text.split(_START)[0]
            + _START
            + "\n\n"
            + markdown(matrix, zh=zh)
            + "\n\n"
            + _END
            + text.split(_END)[1]
        )
        if updated != text:
            if check:
                raise ValueError(f"{_path(path)} is stale, run python -m tools.svg_coverage docs")
            path.write_text(updated, encoding="utf-8")
