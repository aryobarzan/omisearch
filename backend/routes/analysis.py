import hashlib
import logging
import platform
from datetime import datetime, timezone
from functools import lru_cache
from importlib import metadata as importlib_metadata
from os import getenv
from pathlib import Path
from typing import Annotated

import crud.analysis as crud_analysis
import crud.audit as crud_audit
from analysis.deidentify import minimize_annotations_csv
from analysis.dge import (
    DEFAULT_EPSILON,
    DGEValidationError,
    TestMethod,
    run_dge_from_csv,
)
from analysis.network import NetworkValidationError, build_interaction_network_from_csv
from core.dependencies import get_current_user
from core.rate_limit import rate_limit_analysis
from database.session import get_db
from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from models.analysis import AnalysisRun, AnalysisStatus
from models.audit import AuditAction
from models.user import User
from schemas.analysis import (
    AnalysisManifestSchema,
    AnalysisRunDetailSchema,
    AnalysisRunRequestSchema,
    AnalysisRunSummarySchema,
    AnalysisSampleCreateSchema,
    AuditEventSchema,
    ManifestEnvironmentSchema,
    ManifestInputsSchema,
    ManifestOutputsSchema,
    ManifestParametersSchema,
    ManifestRunSchema,
    NetworkResponseSchema,
)
from sqlalchemy.orm import Session

router = APIRouter(prefix="/analyses", tags=["analyses"])
logger = logging.getLogger(__name__)

MAX_CSV_BYTES = 10 * 1024 * 1024  # 10 MB
MANIFEST_TRACKED_PACKAGES = ("fastapi", "numpy", "pandas", "scipy", "statsmodels")


@lru_cache(maxsize=1)
def _get_runtime_environment() -> ManifestEnvironmentSchema:
    """Collect Python and core scientific library versions for provenance manifests."""
    packages: dict[str, str] = {}
    for pkg in MANIFEST_TRACKED_PACKAGES:
        try:
            packages[pkg] = importlib_metadata.version(pkg)
        except importlib_metadata.PackageNotFoundError:
            packages[pkg] = "unknown"
    return ManifestEnvironmentSchema(
        python=platform.python_version(),
        packages=packages,
    )


def _get_sample_data_dir() -> Path:
    """Resolve the sample_data directory from SAMPLE_DATA_DIR or the repo root."""
    env_dir = getenv("SAMPLE_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    return Path(__file__).resolve().parents[2] / "sample_data"


def _read_sample_file(filename: str) -> tuple[str, str]:
    """Read a UTF-8 CSV from sample_data/, returning (text, sha256_hex) of the raw bytes."""
    path = _get_sample_data_dir() / filename
    try:
        raw = path.read_bytes()
    except OSError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Sample dataset file '{filename}' could not be read.",
        ) from e
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Sample dataset file '{filename}' is not valid UTF-8.",
        ) from e
    return text, hashlib.sha256(raw).hexdigest()


async def _read_upload_csv(upload: UploadFile, label: str) -> tuple[str, str]:
    """Read and validate an uploaded CSV (max 10 MB, non-empty UTF-8), returning (text, sha256_hex)."""
    raw = await upload.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"{label} CSV exceeds maximum allowed size (10 MB).",
        )
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise HTTPException(
            status_code=400, detail=f"{label} CSV must be UTF-8 encoded."
        ) from e
    if not text.strip():
        raise HTTPException(status_code=400, detail=f"{label} CSV is empty.")
    return text, hashlib.sha256(raw).hexdigest()


def _get_user_run(db: Session, analysis_id: int, user_id: int) -> AnalysisRun:
    """Fetch an AnalysisRun owned by user_id or raise 404."""
    run = crud_analysis.get_analysis_run_for_user(db, analysis_id, user_id)
    if not run:
        raise HTTPException(status_code=404, detail="Analysis run not found.")
    return run


def _execute_dge_for_run(
    db: Session,
    run: AnalysisRun,
    *,
    test_method: TestMethod,
    is_log2: bool,
    reference_group: str | None = None,
) -> AnalysisRun:
    """Run DGE on a stored AnalysisRun, saving results or marking it failed on validation error."""
    try:
        dge_result = run_dge_from_csv(
            run.expression_csv,
            run.annotations_csv,
            test_method=test_method,
            is_log2=is_log2,
            reference_group=reference_group,
        )
    except DGEValidationError as e:
        crud_analysis.mark_analysis_failed(db, run)
        raise HTTPException(status_code=400, detail=str(e)) from e

    return crud_analysis.save_analysis_results(db, run, dge_result)


@router.post(
    "/upload",
    response_model=AnalysisRunSummarySchema,
    status_code=201,
    dependencies=[Depends(rate_limit_analysis)],
)
async def upload_analysis(
    request: Request,
    expression_file: Annotated[UploadFile, File()],
    annotations_file: Annotated[UploadFile, File()],
    name: Annotated[str, Form()] = "Uploaded Analysis",
    test_method: Annotated[TestMethod, Form()] = TestMethod.welch_t,
    is_log2: Annotated[bool, Form()] = True,
    auto_run: Annotated[bool, Form()] = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload expression and annotation CSVs to create a new analysis run (optionally running DGE immediately)."""
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 120:
        raise HTTPException(
            status_code=400,
            detail="Analysis name must be between 1 and 120 characters.",
        )

    expression_csv, expression_sha256 = await _read_upload_csv(
        expression_file, "Expression"
    )
    annotations_csv, annotations_sha256 = await _read_upload_csv(
        annotations_file, "Annotations"
    )

    # Data minimization: strip any extra clinical columns beyond `sample,group` before storage.
    minimization = minimize_annotations_csv(annotations_csv)
    if minimization.was_minimized:
        annotations_csv = minimization.csv_text
        annotations_sha256 = hashlib.sha256(annotations_csv.encode("utf-8")).hexdigest()
        logger.info(
            "Stripped %d extra metadata column(s) from annotations CSV on upload (user_id=%s).",
            len(minimization.dropped_columns),
            current_user.id,
        )
    if minimization.suspicious_sample_ids:
        logger.warning(
            "Detected %d potentially identifiable sample ID(s) in uploaded annotations (user_id=%s).",
            len(minimization.suspicious_sample_ids),
            current_user.id,
        )

    dge_result = None
    if auto_run:
        try:
            dge_result = run_dge_from_csv(
                expression_csv,
                annotations_csv,
                test_method=test_method,
                is_log2=is_log2,
            )
        except DGEValidationError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    run = crud_analysis.create_analysis_run(
        db,
        user_id=current_user.id,
        name=clean_name,
        expression_csv=expression_csv,
        annotations_csv=annotations_csv,
        expression_sha256=expression_sha256,
        annotations_sha256=annotations_sha256,
        test_method=test_method,
        is_log2=is_log2,
    )
    crud_audit.record_audit_event(
        db,
        action=AuditAction.analysis_upload,
        user_id=current_user.id,
        resource_id=run.id,
        request=request,
        details={
            "source": "upload",
            "expression_sha256": expression_sha256,
            "annotations_sha256": annotations_sha256,
            "dropped_pii_columns": len(minimization.dropped_columns),
            "suspicious_sample_ids": len(minimization.suspicious_sample_ids),
        },
    )
    if dge_result is not None:
        run = crud_analysis.save_analysis_results(db, run, dge_result)
        crud_audit.record_audit_event(
            db,
            action=AuditAction.analysis_run,
            user_id=current_user.id,
            resource_id=run.id,
            request=request,
            details={
                "test_method": run.test_method.value,
                "is_log2": run.is_log2,
                "total_genes": run.total_genes,
                "significant_genes": run.significant_genes,
            },
        )
    return run


@router.post(
    "/sample",
    response_model=AnalysisRunSummarySchema,
    status_code=201,
    dependencies=[Depends(rate_limit_analysis)],
)
def create_sample_analysis(
    request: Request,
    payload: Annotated[AnalysisSampleCreateSchema | None, Body()] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create an analysis run preloaded with the bundled simulated sample dataset and interaction network."""
    opts = payload or AnalysisSampleCreateSchema()
    expression_csv, expression_sha256 = _read_sample_file("expression.csv")
    annotations_csv, annotations_sha256 = _read_sample_file("annotations.csv")
    interactions_csv, interactions_sha256 = _read_sample_file("interactions.csv")

    run = crud_analysis.create_analysis_run(
        db,
        user_id=current_user.id,
        name=opts.name,
        expression_csv=expression_csv,
        annotations_csv=annotations_csv,
        interactions_csv=interactions_csv,
        expression_sha256=expression_sha256,
        annotations_sha256=annotations_sha256,
        interactions_sha256=interactions_sha256,
        test_method=opts.test_method,
        is_log2=opts.is_log2,
    )
    crud_audit.record_audit_event(
        db,
        action=AuditAction.analysis_upload,
        user_id=current_user.id,
        resource_id=run.id,
        request=request,
        details={
            "source": "sample",
            "expression_sha256": expression_sha256,
            "annotations_sha256": annotations_sha256,
            "interactions_sha256": interactions_sha256,
            "dropped_pii_columns": 0,
        },
    )

    if opts.auto_run:
        run = _execute_dge_for_run(
            db,
            run,
            test_method=opts.test_method,
            is_log2=opts.is_log2,
        )
        crud_audit.record_audit_event(
            db,
            action=AuditAction.analysis_run,
            user_id=current_user.id,
            resource_id=run.id,
            request=request,
            details={
                "test_method": run.test_method.value,
                "is_log2": run.is_log2,
                "total_genes": run.total_genes,
                "significant_genes": run.significant_genes,
            },
        )

    return run


@router.post(
    "/{analysis_id}/run",
    response_model=AnalysisRunDetailSchema,
    dependencies=[Depends(rate_limit_analysis)],
)
def run_analysis(
    analysis_id: int,
    request: Request,
    options: Annotated[AnalysisRunRequestSchema | None, Body()] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Execute (or re-run) differential gene expression analysis on a stored run."""
    run = _get_user_run(db, analysis_id, current_user.id)

    run = _execute_dge_for_run(
        db,
        run,
        test_method=options.test_method if options else run.test_method,
        is_log2=options.is_log2 if options else run.is_log2,
        reference_group=options.reference_group if options else None,
    )
    crud_audit.record_audit_event(
        db,
        action=AuditAction.analysis_run,
        user_id=current_user.id,
        resource_id=run.id,
        request=request,
        details={
            "test_method": run.test_method.value,
            "is_log2": run.is_log2,
            "total_genes": run.total_genes,
            "significant_genes": run.significant_genes,
        },
    )
    return run


@router.get("", response_model=list[AnalysisRunSummarySchema])
def list_analyses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all analysis runs owned by the authenticated user, newest first.

    Returns lightweight summaries (omitting raw CSVs and per-gene `results`) so
    the dashboard list stays fast even with many runs.
    """
    return crud_analysis.list_analysis_runs_for_user(db, current_user.id)


@router.get("/{analysis_id}", response_model=AnalysisRunDetailSchema)
def get_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve full detail (including per-gene DGE `results`) for a single owned analysis run."""
    return _get_user_run(db, analysis_id, current_user.id)


@router.get("/{analysis_id}/manifest", response_model=AnalysisManifestSchema)
def get_analysis_manifest(
    analysis_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return a structured provenance manifest (checksums, parameters, outputs, runtime versions) for a run."""
    run = _get_user_run(db, analysis_id, current_user.id)

    fold_change_formula = (
        "mean(group_b) - mean(group_a)"
        if run.is_log2
        else "log2((mean(group_b) + eps) / (mean(group_a) + eps))"
    )
    results_sha256 = (
        hashlib.sha256(run.results_json.encode("utf-8")).hexdigest()
        if run.results_json
        else None
    )

    crud_audit.record_audit_event(
        db,
        action=AuditAction.analysis_manifest_export,
        user_id=current_user.id,
        resource_id=run.id,
        request=request,
        details={"results_sha256": results_sha256},
    )

    return AnalysisManifestSchema(
        generated_at=datetime.now(timezone.utc),
        run=ManifestRunSchema(
            id=run.id,
            name=run.name,
            status=run.status,
            created_at=run.created_at,
            updated_at=run.updated_at,
        ),
        inputs=ManifestInputsSchema(
            expression_csv_sha256=run.expression_sha256,
            annotations_csv_sha256=run.annotations_sha256,
            interactions_csv_sha256=run.interactions_sha256,
            has_interactions=run.has_interactions,
        ),
        parameters=ManifestParametersSchema(
            test_method=run.test_method,
            is_log2=run.is_log2,
            fold_change_formula=fold_change_formula,
            pseudocount_eps=DEFAULT_EPSILON,
            fdr_method="fdr_bh",
            missing_value_strategy="strict",
            normalization="none",
            group_a=run.group_a,
            group_b=run.group_b,
            n_group_a=run.n_group_a,
            n_group_b=run.n_group_b,
        ),
        outputs=ManifestOutputsSchema(
            total_genes=run.total_genes,
            significant_genes=run.significant_genes,
            dropped_genes=0,
            results_sha256=results_sha256,
        ),
        environment=_get_runtime_environment(),
    )


@router.get("/{analysis_id}/audit", response_model=list[AuditEventSchema])
def get_analysis_audit_trail(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the append-only audit trail for a single owned analysis run, newest first."""
    run = _get_user_run(db, analysis_id, current_user.id)
    return crud_audit.list_audit_events_for_analysis(
        db, user_id=current_user.id, analysis_id=run.id
    )


@router.delete("/{analysis_id}", status_code=204)
def delete_analysis(
    analysis_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Permanently delete an owned analysis run and record an append-only deletion audit event."""
    run = _get_user_run(db, analysis_id, current_user.id)
    run_id = run.id
    details = {
        "name": run.name,
        "expression_sha256": run.expression_sha256,
    }
    crud_analysis.delete_analysis_run(db, run)
    crud_audit.record_audit_event(
        db,
        action=AuditAction.analysis_delete,
        user_id=current_user.id,
        resource_id=run_id,
        request=request,
        details=details,
    )
    return Response(status_code=204)


@router.post("/{analysis_id}/network", response_model=NetworkResponseSchema)
async def build_analysis_network(
    analysis_id: int,
    request: Request,
    interactions_file: Annotated[UploadFile | None, File()] = None,
    use_sample: Annotated[bool, Form()] = False,
    padj_threshold: Annotated[float, Form()] = 0.05,
    lfc_threshold: Annotated[float, Form()] = 1.0,
    min_score: Annotated[float | None, Form()] = None,
    include_isolated: Annotated[bool, Form()] = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Build a Cytoscape-ready interaction subgraph filtered to significant genes of a completed run."""
    run = _get_user_run(db, analysis_id, current_user.id)
    if run.status != AnalysisStatus.completed or not run.results_json:
        raise HTTPException(
            status_code=400,
            detail="Analysis run has not completed yet. Run DGE analysis first.",
        )

    should_persist = False
    interactions_sha256: str | None = None
    if interactions_file is not None:
        interactions_csv, interactions_sha256 = await _read_upload_csv(
            interactions_file, "Interactions"
        )
        should_persist = True
    elif use_sample:
        interactions_csv, interactions_sha256 = _read_sample_file("interactions.csv")
        should_persist = True
    elif run.interactions_csv:
        interactions_csv = run.interactions_csv
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide an interactions CSV file or set use_sample=true.",
        )

    try:
        network_result = build_interaction_network_from_csv(
            run.results,
            interactions_csv,
            padj_threshold=padj_threshold,
            lfc_threshold=lfc_threshold,
            min_score=min_score,
            include_isolated=include_isolated,
        )
    except NetworkValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    if should_persist:
        crud_analysis.save_analysis_interactions(
            db,
            run,
            interactions_csv,
            interactions_sha256=interactions_sha256,
        )

    result_dict = network_result.to_dict()
    crud_audit.record_audit_event(
        db,
        action=AuditAction.analysis_network_build,
        user_id=current_user.id,
        resource_id=run.id,
        request=request,
        details={
            "padj_threshold": padj_threshold,
            "lfc_threshold": lfc_threshold,
            "node_count": result_dict["node_count"],
            "edge_count": result_dict["edge_count"],
            "uploaded_new_file": interactions_file is not None,
        },
    )

    return result_dict
