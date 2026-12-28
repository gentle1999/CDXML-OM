"""A feature is a visible claim with separate CDXML and SVG witnesses."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Feature:
    key: str
    en: str
    zh: str
    cdxml: str  # XPath against the source, including expected diagnostic targets.
    svg: str  # XPath against the result. The 's' prefix is the SVG namespace.
    group: str = ""  # Defaults to key. Several features can share a large drawing.
    diagnostic: str = ""  # Expected tag for every matching source object.
    missing: str = ""  # Known omitted object, identifiable even without a PNG.

    @property
    def samples(self) -> str:
        return self.group or self.key
