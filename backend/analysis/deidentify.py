"""De-identification and data-minimization helpers for uploaded omics CSVs.

Independent of FastAPI so logic is easy to unit-test.
"""

from __future__ import annotations

from dataclasses import dataclass
import io
import re
from typing import Iterable

import pandas as pd

REQUIRED_ANNOTATION_COLUMNS = ("sample", "group")

# High-confidence direct-identifier patterns that should not appear in sample IDs.
_SUSPICIOUS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+"),  # email address
    re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)"),  # SSN-like pattern
    re.compile(r"(?<!\d)(?:19|20)\d{2}[-/]\d{2}[-/]\d{2}(?!\d)"),  # ISO date (e.g. DOB)
    re.compile(r"(?<!\d)\d{2}/\d{2}/(?:19|20)\d{2}(?!\d)"),  # US date (e.g. DOB)
    re.compile(r"(?i)(?<![a-z0-9])mrn[-_:\s]?\d{4,}(?!\d)"),  # Medical Record Number prefix
)


@dataclass(frozen=True)
class AnnotationsMinimizationResult:
    """Outcome of minimizing an annotations CSV to only `sample,group`."""

    csv_text: str
    dropped_columns: tuple[str, ...]
    suspicious_sample_ids: tuple[str, ...]

    @property
    def was_minimized(self) -> bool:
        return len(self.dropped_columns) > 0


def detect_suspicious_sample_ids(sample_ids: Iterable[str]) -> tuple[str, ...]:
    """Return unique sample IDs matching direct-identifier patterns (email, SSN, DOB, MRN)."""
    flagged: list[str] = []
    seen: set[str] = set()
    for raw in sample_ids:
        val = str(raw).strip()
        if not val or val in seen:
            continue
        if any(pat.search(val) for pat in _SUSPICIOUS_PATTERNS):
            flagged.append(val)
            seen.add(val)
    return tuple(flagged)


def minimize_annotations_csv(annotations_csv: str) -> AnnotationsMinimizationResult:
    """Strip any extra columns beyond `sample,group` from an annotations CSV.

    If the CSV cannot be parsed or lacks `sample`/`group`, returns the original text
    unchanged so downstream validation raises the descriptive `DGEValidationError`.
    """
    if not annotations_csv.strip():
        return AnnotationsMinimizationResult(
            csv_text=annotations_csv,
            dropped_columns=(),
            suspicious_sample_ids=(),
        )

    try:
        df = pd.read_csv(
            io.StringIO(annotations_csv),
            dtype=str,
            keep_default_na=False,
        )
    except Exception:
        return AnnotationsMinimizationResult(
            csv_text=annotations_csv,
            dropped_columns=(),
            suspicious_sample_ids=(),
        )

    stripped_cols = [str(c).strip() for c in df.columns]
    df.columns = stripped_cols

    if not all(col in df.columns for col in REQUIRED_ANNOTATION_COLUMNS):
        return AnnotationsMinimizationResult(
            csv_text=annotations_csv,
            dropped_columns=(),
            suspicious_sample_ids=(),
        )

    extra_cols = tuple(
        col for col in stripped_cols if col not in REQUIRED_ANNOTATION_COLUMNS
    )
    suspicious = detect_suspicious_sample_ids(df["sample"].tolist())

    if not extra_cols:
        # Preserve original text byte-for-byte when no extra columns exist.
        return AnnotationsMinimizationResult(
            csv_text=annotations_csv,
            dropped_columns=(),
            suspicious_sample_ids=suspicious,
        )

    minimized_df = df.loc[:, list(REQUIRED_ANNOTATION_COLUMNS)]
    minimized_csv = minimized_df.to_csv(index=False, lineterminator="\n")
    return AnnotationsMinimizationResult(
        csv_text=minimized_csv,
        dropped_columns=extra_cols,
        suspicious_sample_ids=suspicious,
    )
