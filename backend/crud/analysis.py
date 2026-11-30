import hashlib
import json

from analysis.dge import DGEAnalysisResult, TestMethod
from models.analysis import AnalysisRun, AnalysisStatus
from sqlalchemy import select
from sqlalchemy.orm import Session


def _sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


# Create a new pending analysis run storing the uploaded/sample CSV inputs and SHA-256 digests.
def create_analysis_run(
    db: Session,
    *,
    user_id: int,
    name: str,
    expression_csv: str,
    annotations_csv: str,
    interactions_csv: str | None = None,
    expression_sha256: str | None = None,
    annotations_sha256: str | None = None,
    interactions_sha256: str | None = None,
    test_method: TestMethod = TestMethod.welch_t,
    is_log2: bool = True,
) -> AnalysisRun:
    run = AnalysisRun(
        user_id=user_id,
        name=name,
        status=AnalysisStatus.pending,
        test_method=test_method,
        is_log2=is_log2,
        expression_csv=expression_csv,
        annotations_csv=annotations_csv,
        interactions_csv=interactions_csv,
        expression_sha256=expression_sha256 or _sha256_text(expression_csv),
        annotations_sha256=annotations_sha256 or _sha256_text(annotations_csv),
        interactions_sha256=(
            interactions_sha256
            if interactions_sha256 is not None
            else (_sha256_text(interactions_csv) if interactions_csv is not None else None)
        ),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


# Return all analysis runs owned by the given user, newest first.
def list_analysis_runs_for_user(db: Session, user_id: int) -> list[AnalysisRun]:
    stmt = (
        select(AnalysisRun)
        .where(AnalysisRun.user_id == user_id)
        .order_by(AnalysisRun.created_at.desc(), AnalysisRun.id.desc())
    )
    return list(db.execute(stmt).scalars().all())


# Fetch a single analysis run scoped to the authenticated user (returns None if missing or owned by someone else).
def get_analysis_run_for_user(
    db: Session, run_id: int, user_id: int
) -> AnalysisRun | None:
    stmt = select(AnalysisRun).where(
        AnalysisRun.id == run_id,
        AnalysisRun.user_id == user_id,
    )
    return db.execute(stmt).scalar_one_or_none()


# Persist DGE summary metadata and serialized per-gene results onto an existing AnalysisRun.
def save_analysis_results(
    db: Session, run: AnalysisRun, dge_result: DGEAnalysisResult
) -> AnalysisRun:
    run.status = AnalysisStatus.completed
    run.test_method = dge_result.test_method
    run.is_log2 = dge_result.is_log2
    run.group_a = dge_result.group_a
    run.group_b = dge_result.group_b
    run.n_group_a = dge_result.n_group_a
    run.n_group_b = dge_result.n_group_b
    run.total_genes = dge_result.total_genes
    run.significant_genes = sum(
        1 for r in dge_result.results if r.adjusted_p_value <= 0.05
    )
    run.results_json = json.dumps([r.to_dict() for r in dge_result.results])
    db.commit()
    db.refresh(run)
    return run


# Mark an analysis run as failed when DGE execution cannot complete.
def mark_analysis_failed(db: Session, run: AnalysisRun) -> AnalysisRun:
    run.status = AnalysisStatus.failed
    db.commit()
    db.refresh(run)
    return run


# Persist a validated gene-gene interactions edge-list CSV and its SHA-256 digest onto an existing AnalysisRun.
def save_analysis_interactions(
    db: Session,
    run: AnalysisRun,
    interactions_csv: str,
    *,
    interactions_sha256: str | None = None,
) -> AnalysisRun:
    run.interactions_csv = interactions_csv
    run.interactions_sha256 = interactions_sha256 or _sha256_text(interactions_csv)
    db.commit()
    db.refresh(run)
    return run


# Permanently delete an AnalysisRun record (for data lifecycle / right-to-erasure).
def delete_analysis_run(db: Session, run: AnalysisRun) -> None:
    db.delete(run)
    db.commit()
