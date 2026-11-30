#### Main design decisions

- **Zero-config stack:** FastAPI + SQLite (`WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, `foreign_keys=ON`) and Next.js launch via `docker compose up --build`. Auth uses Argon2 and RS256 JWTs (ephemeral keypair, no `.env` needed; refresh/reset tokens omitted to stay focused) plus sliding-window rate limiting (`backend/core/rate_limit.py`).
- **Governance, provenance & modularity:** Pure-Python analysis (`backend/analysis/`) is isolated for unit testing. Uploads apply two-layer de-identification (optional browser sample-ID pseudonymization with local key-map export + backend stripping of extra annotation columns). Runs store input SHA-256 digests, export an IEEE 2791-2020 BioCompute-inspired `manifest.json`, and log an append-only audit trail (`audit_events`).
- **Frictionless input & validation:** For non-coders, CSV cards support drag-and-drop, browsing, raw text toggle, or `Tab`-focus paste. Client validation catches missing columns, duplicate IDs, replicate shortages, sample/scale mismatches, and non-numeric values before upload.
- **Consistent UI:** Built with [Material Design 3](https://m3.material.io/) tokens (`globals.css`, `components.css`) and tabular `Google Sans Code` font, featuring statistical explainer dialogs, sortable/filterable results, CSV export, and a one-click Quick-Start sample (MSigDB Hallmark + STRING-style edges) populating both DGE results and a [Cytoscape.js](https://js.cytoscape.org/) network.

#### Statistical tests & Multiple-testing correction

- **Welch's t-test (default) & Mann–Whitney U:** Welch's parametric test runs on log2 values without assuming equal variances (strong power at small replicate counts); Mann–Whitney U provides a rank-based option for skewed data or outliers. Control baselines auto-detect and constant genes are handled safely.
- **Benjamini–Hochberg (BH) FDR:** Researched multiple-testing correction ([YouTube](https://www.youtube.com/watch?v=L3nlGfSyHV0)) and confirmed BH is standard in DGE to control the **False Discovery Rate** across hundreds of gene tests.

#### Areas for improvement

- **Preprocessing, methods & visualizations:** Add configurable missing-value handling and normalization (e.g., sample-median centering), link gene symbols to MSigDB, and validate additional statistical models/plots with domain users.
- **Large omics storage & optimization:** Offload large matrices to compressed object storage (S3/MinIO) for deduplication/scale, and vectorize `scipy.stats` across `axis=1` for full-transcriptome (20k+ gene) matrices.
- **Async pipelines & horizontal scaling:** Move heavy runs to an async queue (Redis) with step-by-step SSE progress tracking (`ingest → preprocess → ...`). For load-balanced nodes, migrate to PostgreSQL, move rate limiting to Redis, and add Playwright E2E tests in CI.

#### Tools & code reuse

- **Prior code:** Adapted JWT auth and Docker setup from my past [FastAPI](https://github.com/aryobarzan/photo_classification-fastapi) and [Next.js](https://github.com/aryobarzan/photo-classification-nextjs) projects. Derived color tokens via Google's [Material Theme Builder](https://material-foundation.github.io/material-theme-builder/).
- **AI assistance:** Used Google Gemini 4 models (having previously used Claude Code) for unit tests, validation, and complex UI (CSV dropzone, Cytoscape). I always plan with the model first and generate code in small steps so I can inspect and iterate on every segment myself.
