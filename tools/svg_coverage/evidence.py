"""Validate the retained pixel counts against live inputs, SVGs and negative controls."""

from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256

from tools.chemdraw_corpus.records import exact_keys, mapping, string
from tools.svg_compare import artwork_bytes
from tools.svg_compare.report import png_size

from .browser import algorithms
from .drawings import Drawing
from .regions import REGIONS, regions_for, variants

MIN_NEAR = 0.97
MIN_DROP = 0.10


@dataclass(frozen=True)
class Pixels:
    ref: int
    svg: int
    shared: int
    missed: int
    extra: int
    changed: int = 0

    @property
    def exact(self) -> float:
        return 2 * self.shared / (self.ref + self.svg)

    @property
    def near(self) -> float:
        recall = 1 - self.missed / self.ref
        precision = 1 - self.extra / self.svg if self.svg else 0
        if not recall or not precision:
            return 0
        return 2 * recall * precision / (recall + precision)

    @classmethod
    def parse(cls, raw: object, name: str, size: int, *, local: bool = False) -> Pixels:
        data = mapping(raw, name)
        fields = {"ref", "svg", "shared", "missed", "extra"}
        if local:
            fields.add("changed")
        exact_keys(data, fields, name)
        if any(type(value) is not int or value < 0 for value in data.values()):
            raise ValueError(f"{name}: invalid pixel count")
        pixels = cls(**data)
        if not (
            0 < pixels.ref <= size
            and pixels.shared + pixels.missed <= pixels.ref
            and pixels.shared + pixels.extra <= pixels.svg
            and pixels.ref + pixels.svg - pixels.shared <= size
            and pixels.changed <= pixels.shared
        ):
            raise ValueError(f"{name}: inconsistent pixel counts")
        return pixels


@dataclass(frozen=True)
class Crop:
    actual: Pixels
    control: Pixels | None

    def sensitive(self, *, color: bool) -> bool:
        """A bad variant must be distinguishable using the feature's own metric."""
        if self.control is None:
            return False
        if color:
            return (
                self.actual.shared > 0
                and self.actual.changed == 0
                and self.control.changed == self.control.shared > 0
                and self.actual == replace(self.control, changed=0)
            )
        return self.control.near < MIN_NEAR and self.actual.near - self.control.near >= MIN_DROP


@dataclass(frozen=True)
class Measurements:
    chromium: str
    pages: dict[str, Pixels]
    regions: dict[str, Crop]

    @property
    def page_totals(self) -> Pixels:
        """Count a reference once, even when several features use its page."""
        pages = self.pages.values()
        return Pixels(
            ref=sum(p.ref for p in pages),
            svg=sum(p.svg for p in pages),
            shared=sum(p.shared for p in pages),
            missed=sum(p.missed for p in pages),
            extra=sum(p.extra for p in pages),
        )


def _crop(
    key: str, raw: object, control_digest: str | None, width: int, height: int, page: Pixels
) -> Crop:
    region = REGIONS[key]
    entry = mapping(raw, key)
    expected = {"box", "pixels"}
    if region.control:
        expected.update(("control", "control_svg"))
    exact_keys(entry, expected, key)
    x, y, right, bottom = region.box
    if entry["box"] != list(region.box) or not (
        0 <= x < right <= width and 0 <= y < bottom <= height
    ):
        raise ValueError(f"{key}: invalid or stale reference box")
    size = (right - x) * (bottom - y)
    actual = Pixels.parse(entry["pixels"], key, size, local=True)
    if actual.ref > page.ref or actual.svg > page.svg or actual.shared > page.shared:
        raise ValueError(f"{key}: region exceeds page counts")
    control = None
    if region.control:
        if not control_digest or control_digest != entry["control_svg"]:
            raise ValueError(f"{key}: stale or identical negative control")
        control = Pixels.parse(entry["control"], f"{key} control", size, local=True)
        if control.ref != actual.ref:
            raise ValueError(f"{key}: control used different reference pixels")
    return Crop(actual, control)


def validate(raw: object, drawings: dict[str, Drawing]) -> Measurements:
    data = mapping(raw, "measurements")
    exact_keys(data, {"schema_version", "chromium", "algorithms", "pages"}, "measurements")
    if data["schema_version"] != 1 or data["algorithms"] != algorithms():
        raise ValueError("stale measurements format or comparison algorithm")
    entries = mapping(data["pages"], "pages")
    exact_keys(entries, {name for name, d in drawings.items() if d.sample.reference}, "pages")
    pages: dict[str, Pixels] = {}
    regions: dict[str, Crop] = {}
    for name, raw_entry in entries.items():
        drawing = drawings[name]
        entry = mapping(raw_entry, name)
        hashes = drawing.hashes()
        fields = {*hashes, "pixels", "regions"}
        if drawing.sample.on_white:
            fields.add("on_white")
            if entry.get("on_white") is not True:
                raise ValueError(f"{name}: stale foreground mode")
        exact_keys(entry, fields, name)
        for field, digest in hashes.items():
            if entry[field] != digest:
                raise ValueError(f"{name}: stale {field} hash, remeasure before reporting")
        width, height = png_size(drawing.sample.pair().reference)
        page = pages[name] = Pixels.parse(entry["pixels"], name, width * height)
        crops = mapping(entry["regions"], f"{name} regions")
        exact_keys(crops, set(regions_for(name)), f"{name} regions")
        digests: dict[str, str] = {}
        for _, keys, variant in variants(drawing, crops):
            digest = sha256(artwork_bytes(variant)).hexdigest()
            if digest == hashes["svg"]:
                raise ValueError(f"{keys[0]}: identical negative control")
            digests.update(dict.fromkeys(keys, digest))
        for key, source in crops.items():
            regions[key] = _crop(key, source, digests.get(key), width, height, page)
    return Measurements(string(data["chromium"], "chromium"), pages, regions)
