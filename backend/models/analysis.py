from datetime import datetime
from enum import StrEnum
import json

from analysis.dge import TestMethod
from database.base import Base
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column


class AnalysisStatus(StrEnum):
    """Lifecycle states for a stored DGE analysis run."""

    pending = "pending"
    completed = "completed"
    failed = "failed"


class AnalysisRun(Base):
    """SQLAlchemy ORM model representing a user's uploaded dataset and DGE analysis run.

    Stores raw expression/annotation CSVs so DGE can be executed or re-run with
    different options without re-uploading, along with summary metrics and
    serialized per-gene results once completed.
    """

    __tablename__ = "analysis_runs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # Owner of this analysis run (cascade deletes runs if user is removed)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Display label shown in the dashboard's recent runs list
    name: Mapped[str] = mapped_column(String(120))
    # Lifecycle state: pending (uploaded), completed (DGE ran), or failed
    status: Mapped[AnalysisStatus] = mapped_column(default=AnalysisStatus.pending)
    # Statistical test used for p-value calculation (welch_t or mann_whitney)
    test_method: Mapped[TestMethod] = mapped_column(default=TestMethod.welch_t)
    # Whether expression values are already log2-transformed (affects log2FC formula)
    is_log2: Mapped[bool] = mapped_column(Boolean, default=True)

    # Summary metadata populated once DGE completes
    group_a: Mapped[str | None] = mapped_column(String(64), nullable=True)  # reference/control group name
    group_b: Mapped[str | None] = mapped_column(String(64), nullable=True)  # comparison/treated group name
    n_group_a: Mapped[int | None] = mapped_column(Integer, nullable=True)  # sample count in group_a
    n_group_b: Mapped[int | None] = mapped_column(Integer, nullable=True)  # sample count in group_b
    total_genes: Mapped[int | None] = mapped_column(Integer, nullable=True)  # total genes evaluated
    significant_genes: Mapped[int | None] = mapped_column(Integer, nullable=True)  # genes with padj <= 0.05

    # Raw CSV inputs retained so the run can be executed or re-run without re-uploading
    expression_csv: Mapped[str] = mapped_column(Text)
    annotations_csv: Mapped[str] = mapped_column(Text)
    # Optional gene-gene interaction edge list CSV (preloaded for sample runs, saved on upload)
    interactions_csv: Mapped[str | None] = mapped_column(Text, nullable=True)
    # SHA-256 hex digests of raw ingested CSV bytes for input provenance verification
    expression_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    annotations_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    interactions_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # JSON-serialized list of per-gene DGE results once status == completed
    results_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Managed by SQLite's CURRENT_TIMESTAMP (UTC)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    @property
    def has_interactions(self) -> bool:
        """Return True if an interactions edge-list CSV is stored on this run."""
        return bool(self.interactions_csv and self.interactions_csv.strip())

    @property
    def results(self) -> list[dict]:
        """Return decoded `results_json` as a list of gene result dicts (empty if not yet run)."""
        if not self.results_json:
            return []
        return json.loads(self.results_json)
