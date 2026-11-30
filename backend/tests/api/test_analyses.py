"""API tests for analysis upload, DGE execution, listing, detail retrieval, and user isolation."""

from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient

from tests.api.helpers import VALID_ANN_CSV, VALID_EXPR_CSV, register_and_get_headers


def test_upload_run_and_rerun_flow(client: TestClient) -> None:
    """Verify uploading CSVs, running Welch's t-test, re-running with Mann-Whitney U, and fetching detail."""
    headers = register_and_get_headers(client, "alice")
    expected_expr_sha = hashlib.sha256(VALID_EXPR_CSV.encode("utf-8")).hexdigest()
    expected_ann_sha = hashlib.sha256(VALID_ANN_CSV.encode("utf-8")).hexdigest()

    upload_res = client.post(
        "/analyses/upload",
        headers=headers,
        data={"name": "Drug Experiment", "test_method": "welch_t", "is_log2": "true"},
        files={
            "expression_file": ("expression.csv", VALID_EXPR_CSV, "text/csv"),
            "annotations_file": ("annotations.csv", VALID_ANN_CSV, "text/csv"),
        },
    )
    assert upload_res.status_code == 201, upload_res.text
    created = upload_res.json()
    assert created["name"] == "Drug Experiment"
    assert created["status"] == "pending"
    assert created["expression_sha256"] == expected_expr_sha
    assert created["annotations_sha256"] == expected_ann_sha
    assert created["interactions_sha256"] is None
    run_id = created["id"]

    # Run DGE (default options from upload)
    run_res = client.post(f"/analyses/{run_id}/run", headers=headers)
    assert run_res.status_code == 200, run_res.text
    detail = run_res.json()
    assert detail["status"] == "completed"
    assert detail["group_a"] == "control"
    assert detail["group_b"] == "treated"
    assert detail["total_genes"] == 3
    assert detail["significant_genes"] == 2
    assert len(detail["results"]) == 3

    # Re-run with Mann-Whitney U
    rerun_res = client.post(
        f"/analyses/{run_id}/run",
        headers=headers,
        json={"test_method": "mann_whitney", "is_log2": True},
    )
    assert rerun_res.status_code == 200
    assert rerun_res.json()["test_method"] == "mann_whitney"

    # List & Get detail
    list_res = client.get("/analyses", headers=headers)
    assert list_res.status_code == 200
    runs = list_res.json()
    assert len(runs) == 1
    assert runs[0]["id"] == run_id
    assert "results" not in runs[0]  # summary omits full gene array

    get_res = client.get(f"/analyses/{run_id}", headers=headers)
    assert get_res.status_code == 200
    detail_after_get = get_res.json()
    assert len(detail_after_get["results"]) == 3
    assert detail_after_get["expression_sha256"] == expected_expr_sha
    assert detail_after_get["annotations_sha256"] == expected_ann_sha
    assert detail_after_get["interactions_sha256"] is None


def test_upload_auto_run_validation_and_failed_run(client: TestClient) -> None:
    """Verify auto_run rejects bad CSVs without saving a broken row, and /run marks invalid pending runs failed."""
    headers = register_and_get_headers(client, "alice")
    bad_ann = "sample,group\nC1,only_one\nC2,only_one\n"

    # auto_run=true rejects bad CSV with 400 and leaves DB clean
    bad_auto = client.post(
        "/analyses/upload",
        headers=headers,
        data={"name": "Broken Auto", "auto_run": "true"},
        files={
            "expression_file": ("expression.csv", VALID_EXPR_CSV, "text/csv"),
            "annotations_file": ("annotations.csv", bad_ann, "text/csv"),
        },
    )
    assert bad_auto.status_code == 400
    assert "exactly 2 groups" in bad_auto.json()["detail"]
    assert client.get("/analyses", headers=headers).json() == []

    # Uploading pending + calling /run returns 400 and transitions run to status=failed
    pending = client.post(
        "/analyses/upload",
        headers=headers,
        data={"name": "Broken Pending"},
        files={
            "expression_file": ("expression.csv", VALID_EXPR_CSV, "text/csv"),
            "annotations_file": ("annotations.csv", bad_ann, "text/csv"),
        },
    )
    assert pending.status_code == 201
    run_id = pending.json()["id"]

    failed = client.post(f"/analyses/{run_id}/run", headers=headers)
    assert failed.status_code == 400
    assert client.get(f"/analyses/{run_id}", headers=headers).json()["status"] == "failed"


def test_user_isolation(client: TestClient) -> None:
    """Verify users cannot view, run, or build networks on another user's analysis runs."""
    alice_headers = register_and_get_headers(client, "alice")
    bob_headers = register_and_get_headers(client, "bobby")

    sample_res = client.post(
        "/analyses/sample", headers=alice_headers, json={"auto_run": True}
    )
    assert sample_res.status_code == 201
    alice_run_id = sample_res.json()["id"]

    assert client.get("/analyses", headers=bob_headers).json() == []
    assert client.get(f"/analyses/{alice_run_id}", headers=bob_headers).status_code == 404
    assert (
        client.get(f"/analyses/{alice_run_id}/manifest", headers=bob_headers).status_code
        == 404
    )
    assert (
        client.post(f"/analyses/{alice_run_id}/run", headers=bob_headers).status_code
        == 404
    )
    assert (
        client.post(
            f"/analyses/{alice_run_id}/network",
            headers=bob_headers,
            data={"use_sample": "true"},
        ).status_code
        == 404
    )


def test_analysis_manifest_provenance(client: TestClient) -> None:
    """Verify GET /analyses/{id}/manifest returns input/output checksums, parameters, and runtime versions."""
    headers = register_and_get_headers(client, "alice")
    expected_expr_sha = hashlib.sha256(VALID_EXPR_CSV.encode("utf-8")).hexdigest()
    expected_ann_sha = hashlib.sha256(VALID_ANN_CSV.encode("utf-8")).hexdigest()

    # Create a pending run first (linear scale to verify formula + pseudocount_eps)
    upload_res = client.post(
        "/analyses/upload",
        headers=headers,
        data={"name": "Linear Study", "test_method": "welch_t", "is_log2": "false"},
        files={
            "expression_file": ("expression.csv", VALID_EXPR_CSV, "text/csv"),
            "annotations_file": ("annotations.csv", VALID_ANN_CSV, "text/csv"),
        },
    )
    assert upload_res.status_code == 201
    run_id = upload_res.json()["id"]

    # Pending manifest has input checksums but no output digest yet
    pending_res = client.get(f"/analyses/{run_id}/manifest", headers=headers)
    assert pending_res.status_code == 200, pending_res.text
    pending_manifest = pending_res.json()
    assert pending_manifest["manifest_version"] == "1.0"
    assert pending_manifest["application"] == "Omisearch"
    assert pending_manifest["run"]["id"] == run_id
    assert pending_manifest["run"]["status"] == "pending"
    assert pending_manifest["inputs"]["expression_csv_sha256"] == expected_expr_sha
    assert pending_manifest["inputs"]["annotations_csv_sha256"] == expected_ann_sha
    assert pending_manifest["inputs"]["interactions_csv_sha256"] is None
    assert pending_manifest["inputs"]["has_interactions"] is False
    assert pending_manifest["parameters"]["is_log2"] is False
    assert "eps" in pending_manifest["parameters"]["fold_change_formula"]
    assert pending_manifest["parameters"]["fdr_method"] == "fdr_bh"
    assert pending_manifest["outputs"]["results_sha256"] is None

    # Run DGE and verify completed manifest includes output SHA-256, groups, and library versions
    run_res = client.post(f"/analyses/{run_id}/run", headers=headers)
    assert run_res.status_code == 200

    completed_res = client.get(f"/analyses/{run_id}/manifest", headers=headers)
    assert completed_res.status_code == 200, completed_res.text
    manifest = completed_res.json()
    assert manifest["run"]["status"] == "completed"
    assert manifest["generated_at"].endswith("Z")
    assert manifest["run"]["created_at"].endswith("Z")
    assert manifest["parameters"]["group_a"] == "control"
    assert manifest["parameters"]["group_b"] == "treated"
    assert manifest["parameters"]["n_group_a"] == 4
    assert manifest["parameters"]["n_group_b"] == 4
    assert manifest["outputs"]["total_genes"] == 3
    assert manifest["outputs"]["significant_genes"] == 2
    assert manifest["outputs"]["dropped_genes"] == 0
    results_sha = manifest["outputs"]["results_sha256"]
    assert isinstance(results_sha, str) and len(results_sha) == 64

    env = manifest["environment"]
    assert env["python"]
    for pkg in ("fastapi", "numpy", "pandas", "scipy", "statsmodels"):
        assert env["packages"][pkg] and env["packages"][pkg] != "unknown"


def test_upload_minimizes_extra_annotation_columns(client: TestClient) -> None:
    """Verify extra clinical/PII columns in annotations.csv are stripped before DB storage."""
    headers = register_and_get_headers(client, "alice")
    ann_with_phi = (
        "sample,group,patient_name,dob,mrn\n"
        "C1,control,Jane Doe,1980-05-01,MRN10001\n"
        "C2,control,John Roe,1975-08-19,MRN10002\n"
        "C3,control,Pat Kim,1992-03-11,MRN10003\n"
        "C4,control,Sam Lee,1988-12-30,MRN10004\n"
        "T1,treated,Alex Wu,1984-07-07,MRN10005\n"
        "T2,treated,Chris Po,1991-09-14,MRN10006\n"
        "T3,treated,Dana Lin,1978-02-25,MRN10007\n"
        "T4,treated,Evan Cho,1986-11-09,MRN10008\n"
    )
    expected_minimized_csv = (
        "sample,group\n"
        "C1,control\n"
        "C2,control\n"
        "C3,control\n"
        "C4,control\n"
        "T1,treated\n"
        "T2,treated\n"
        "T3,treated\n"
        "T4,treated\n"
    )
    expected_minimized_sha = hashlib.sha256(
        expected_minimized_csv.encode("utf-8")
    ).hexdigest()

    upload_res = client.post(
        "/analyses/upload",
        headers=headers,
        data={"name": "Clinical Cohort", "auto_run": "true"},
        files={
            "expression_file": ("expression.csv", VALID_EXPR_CSV, "text/csv"),
            "annotations_file": ("annotations.csv", ann_with_phi, "text/csv"),
        },
    )
    assert upload_res.status_code == 201, upload_res.text
    created = upload_res.json()
    assert created["status"] == "completed"
    # Stored checksum must match the minimized `sample,group` CSV, not the raw PHI-bearing upload
    assert created["annotations_sha256"] == expected_minimized_sha
