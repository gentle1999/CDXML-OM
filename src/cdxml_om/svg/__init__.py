"""Render a CDXML page to standalone SVG without modifying the document."""

from ._canvas import SVGIssue, SVGRenderError, SVGResult
from ._page import render_page

__all__ = ["SVGIssue", "SVGRenderError", "SVGResult", "render_page"]
