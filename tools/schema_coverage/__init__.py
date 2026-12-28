"""Source-relative feature coverage and pytest run evidence."""

from .report import build_coverage_report, report_json, report_text
from .runner import run_feature_tests
from .sources import CoverageError

__all__ = [
    "CoverageError",
    "build_coverage_report",
    "report_json",
    "report_text",
    "run_feature_tests",
]
