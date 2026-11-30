"""Unit tests for annotations CSV data minimization and direct-identifier heuristics."""

from __future__ import annotations

from analysis.deidentify import (
    detect_suspicious_sample_ids,
    minimize_annotations_csv,
)


def test_minimize_annotations_strips_extra_clinical_columns() -> None:
    raw_csv = (
        "sample,group,patient_name,dob,mrn\n"
        "S1,control,Jane Doe,1985-04-12,MRN123456\n"
        "S2,control,John Smith,1979-11-02,MRN654321\n"
        "S3,treated,Alice Lee,1990-01-22,MRN998877\n"
    )
    res = minimize_annotations_csv(raw_csv)

    assert res.was_minimized is True
    assert res.dropped_columns == ("patient_name", "dob", "mrn")
    assert res.csv_text == (
        "sample,group\n"
        "S1,control\n"
        "S2,control\n"
        "S3,treated\n"
    )
    assert "Jane Doe" not in res.csv_text
    assert "MRN123456" not in res.csv_text
    assert res.suspicious_sample_ids == ()


def test_minimize_annotations_preserves_clean_csv_verbatim() -> None:
    clean_csv = "sample,group\nCTRL_1,control\nTRTD_1,treated\n"
    res = minimize_annotations_csv(clean_csv)

    assert res.was_minimized is False
    assert res.dropped_columns == ()
    assert res.csv_text == clean_csv


def test_minimize_annotations_passes_through_missing_required_columns() -> None:
    bad_csv = "sample,condition\nS1,control\n"
    res = minimize_annotations_csv(bad_csv)

    assert res.was_minimized is False
    assert res.csv_text == bad_csv


def test_detect_suspicious_sample_ids_flags_direct_identifiers() -> None:
    ids = [
        "CTRL_1",
        "TRTD_2",
        "jane.doe@hospital.org",
        "PT_1985-04-12",
        "123-45-6789",
        "MRN-987654",
        "jane.doe@hospital.org",  # duplicate should only appear once
    ]
    flagged = detect_suspicious_sample_ids(ids)
    assert flagged == (
        "jane.doe@hospital.org",
        "PT_1985-04-12",
        "123-45-6789",
        "MRN-987654",
    )
