from datetime import datetime, timezone
from typing import Any

from analysis.dge import DEFAULT_EPSILON, TestMethod
from models.analysis import AnalysisStatus
from pydantic import BaseModel, ConfigDict, Field, field_validator


# Single gene's differential expression statistics returned inside AnalysisRunDetailSchema.
class GeneResultSchema(BaseModel):
    gene: str
    mean_group_a: float
    mean_group_b: float
    log2_fold_change: float
    p_value: float
    adjusted_p_value: float


# Request body for POST /analyses/{id}/run to execute (or re-run) DGE on stored CSVs.
class AnalysisRunRequestSchema(BaseModel):
    test_method: TestMethod = TestMethod.welch_t
    is_log2: bool = True
    reference_group: str | None = None


# Optional request body for POST /analyses/sample to create (and optionally run) the simulated dataset.
class AnalysisSampleCreateSchema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(
        default="Sample Dataset (Simulated)", min_length=1, max_length=120
    )
    test_method: TestMethod = TestMethod.welch_t
    is_log2: bool = True
    auto_run: bool = False


# Lightweight analysis metadata for dashboard lists and create responses (omits raw CSVs and gene array).
class AnalysisRunSummarySchema(BaseModel):
    id: int
    name: str
    status: AnalysisStatus
    test_method: TestMethod
    is_log2: bool
    group_a: str | None = None
    group_b: str | None = None
    n_group_a: int | None = None
    n_group_b: int | None = None
    total_genes: int | None = None
    significant_genes: int | None = None
    has_interactions: bool = False
    expression_sha256: str | None = None
    annotations_sha256: str | None = None
    interactions_sha256: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def ensure_utc(cls, value: datetime) -> datetime:
        # SQLite CURRENT_TIMESTAMP gives us naive UTC datetimes, so we attach UTC as the timezone such that
        # Pydantic serializes standard timestamps with a trailing `Z`.
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


# Full analysis response for GET /analyses/{id} and POST /analyses/{id}/run, including per-gene results.
class AnalysisRunDetailSchema(AnalysisRunSummarySchema):
    results: list[GeneResultSchema] = Field(default_factory=list)


# Cytoscape.js node `data` payload representing a single significant gene.
class CytoscapeNodeDataSchema(BaseModel):
    id: str
    label: str
    log2_fold_change: float
    p_value: float
    adjusted_p_value: float
    mean_group_a: float
    mean_group_b: float
    degree: int


# Cytoscape.js node wrapper: {"data": {...}}.
class CytoscapeNodeSchema(BaseModel):
    data: CytoscapeNodeDataSchema


# Cytoscape.js edge `data` payload linking two interacting significant genes.
class CytoscapeEdgeDataSchema(BaseModel):
    id: str
    source: str
    target: str
    score: float | None = None


# Cytoscape.js edge wrapper: {"data": {...}}.
class CytoscapeEdgeSchema(BaseModel):
    data: CytoscapeEdgeDataSchema


# Response payload for POST /analyses/{id}/network containing filter metadata and Cytoscape elements.
class NetworkResponseSchema(BaseModel):
    padj_threshold: float
    lfc_threshold: float
    min_score: float | None = None
    total_significant_genes: int
    node_count: int
    edge_count: int
    nodes: list[CytoscapeNodeSchema]
    edges: list[CytoscapeEdgeSchema]


# Run identity and UTC lifecycle timestamps inside AnalysisManifestSchema.
class ManifestRunSchema(BaseModel):
    id: int
    name: str
    status: AnalysisStatus
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def ensure_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


# SHA-256 fingerprints of ingested CSV inputs inside AnalysisManifestSchema.
class ManifestInputsSchema(BaseModel):
    expression_csv_sha256: str | None = None
    annotations_csv_sha256: str | None = None
    interactions_csv_sha256: str | None = None
    has_interactions: bool = False


# Exact statistical and preprocessing parameters recorded for reproducibility.
class ManifestParametersSchema(BaseModel):
    test_method: TestMethod
    is_log2: bool
    fold_change_formula: str
    pseudocount_eps: float = DEFAULT_EPSILON
    fdr_method: str = "fdr_bh"
    missing_value_strategy: str = "strict"
    normalization: str = "none"
    group_a: str | None = None
    group_b: str | None = None
    n_group_a: int | None = None
    n_group_b: int | None = None


# Summary metrics and output digest for the computed DGE results.
class ManifestOutputsSchema(BaseModel):
    total_genes: int | None = None
    significant_genes: int | None = None
    dropped_genes: int = 0
    results_sha256: str | None = None


# Runtime Python and core scientific library versions captured at manifest generation.
class ManifestEnvironmentSchema(BaseModel):
    python: str
    packages: dict[str, str]


# BioCompute / RO-Crate inspired provenance manifest returned by GET /analyses/{id}/manifest.
# Inspiration source: https://docs.biocomputeobject.org/bco-domains/
class AnalysisManifestSchema(BaseModel):
    manifest_version: str = "1.0"
    application: str = "Omisearch"
    generated_at: datetime
    run: ManifestRunSchema
    inputs: ManifestInputsSchema
    parameters: ManifestParametersSchema
    outputs: ManifestOutputsSchema
    environment: ManifestEnvironmentSchema

    @field_validator("generated_at", mode="after")
    @classmethod
    def ensure_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


# Single append-only audit event returned by GET /analyses/{id}/audit.
class AuditEventSchema(BaseModel):
    id: int
    created_at: datetime
    action: str
    resource_id: int | None = None
    client_ip_hash: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="after")
    @classmethod
    def ensure_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
