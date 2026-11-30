# Omisearch

- [Overview](#overview)
- [Getting Started](#getting-started)
- [Stack](#stack)
  - [Authentication](#authentication)
    - [Backend](#backend)
    - [Frontend](#frontend)
  - [UI \& Frontend Architecture](#ui--frontend-architecture)
  - [CSV Input Formats](#csv-input-formats)
  - [Statistical Methodology \& Network Filtering](#statistical-methodology--network-filtering)
  - [Database](#database)
  - [Testing](#testing)
    - [Backend](#backend-1)
    - [Frontend](#frontend-1)
  - [Environment Variables](#environment-variables)
- [Miscellaneous](#miscellaneous)
  - [Backend (FastAPI)](#backend-fastapi)
  - [Frontend (Next.js)](#frontend-nextjs)
  - [Other](#other)
- [Screenshots](#screenshots)

**NOTE:** A one-page document on the main design decisions is available here: **[DESIGN_NOTES.pdf](DESIGN_NOTES.pdf)** / **[DESIGN_NOTES.md](DESIGN_NOTES.md)**. To test the app, see the short "[Getting Started](#getting-started)" section below.

## Overview

Omisearch is a web application that makes tabular omics **differential gene expression (DGE)** analysis and **gene–gene interaction network** exploration accessible to non-tech savvy users.

- Users can upload (drag-and-drop, browse, or paste raw CSV text) a gene expression matrix and sample annotations CSV.
  - Alternatively, they can launch the built-in simulated dataset in one click, which preloads both the DGE results and a gene–gene interaction network.
- The output of the statistical tests can be filtered, sorted and exported.
- The user can also explore interactions via color-coded network graphs, powered by [Cytoscape.js](https://js.cytoscape.org/) interaction clusters.

## Getting Started

This monorepo uses **Docker** to start up both the backend and frontend using a single command:

```bash
docker compose up --build -d
```

Afterwards, you can access the app:

- `localhost:3000`: Next.js frontend
  - A demo user is seeded automatically for you to login with:
    - _username:_ `demo`
    - _password:_ `demo1234`
- `localhost:8000`: FastAPI backend, e.g., `localhost:8000/docs` for the generated OpenAPI documentation.

Environment variables have sensible defaults, and the RSA keypair for JWT signing and verification is generated automatically, so no manual .env setup is required.

<div align="center"><img src="./screenshots/_README_BANNER.png" alt="Upload form on the home page of Omisearch" width="600">
<br>
<sub><em>Upload form on the home page of Omisearch.</em></sub>
</div>

## Stack

- **Backend:** FastAPI (Python 3.15)
  - **Database:** SQLite, SQLAlchemy (ORM)
  - **Statistical testing:** `pandas`, `scipy`, `statsmodels` Python packages.
  - **Authentication:** RS256 JWT (via JWKS), password hashing with Argon2 (`pwdlib`)
- **Frontend:** Next.js 16 (App Router, React 19, TypeScript), Tailwind CSS, `lucide-react`
  - **Authentication:** `jose` for JWT signature verification
  - **Form validation:** `react-hook-form`, `zod`
  - **Network graph visualization:** `cytoscape.js`
- **CI:** GitHub Actions (`.github/workflows/ci.yml`)

### Authentication

#### Backend

Users register with a username and password. Upon registration/login, they are issued a signed json web token (JWT), to be attached to all subsequent requests by the frontend which require authentication.

- Signing of the token is done with a keypair (RS256) - this allows the frontend (Next.js) to also perform verification using the public key.
- To keep the user flow simple for this project, refresh tokens are omitted from the authentication flow: the issued authentication token stays valid for an extended duration (24 hours), rather than a standard 15 or 10 minutes, to avoid the need for a periodic refresh of the issued token using a separate refresh token.
- Similarly, reset tokens are omitted, which are typically used to support operations such as secure password resets.
- Passwords are hashed with **Argon2** from the `pwdlib` package.
- To prevent timing-based attacks, a dummy hash check is always performed for non-existent usernames when logging in.

**Note:** given the standard approach taken for the implementation of JWT authentication, I have re-used my Python code from a past [FastAPI project](https://github.com/aryobarzan/photo_classification-fastapi) which similarly implemented username/password authentication with JWT. However, a few aspects from the original code were reworked for this project:

- User data is stored in a lighter SQLite database, rather than in a PostgreSQL database hosted as a separate Docker service.
- The `UserRole` field of the User schema was removed, as this project does not make a distinction between normal users and administrators for any kind of privileged access.
- The route prefix `/users` from the original code was renamed to `/auth`.

#### Frontend

Authentication on the Next.js side is handled server-first using Server Actions, an `httpOnly` cookie, and Next.js 16's `proxy.ts` route guard:

- The `/login` and `/register` forms use `react-hook-form` for instant client-side validation and `useActionState` to submit credentials to Next.js Server Actions (`app/lib/actions/auth.ts`), which re-validate inputs with `zod` before calling the FastAPI backend's `/auth/login` or `/auth/register` endpoints.
- On success, the returned JWT is stored in an `httpOnly` cookie (`token`, `sameSite: "lax"`, 24-hour `maxAge`, `secure` gated by `COOKIE_SECURE`) so client-side JavaScript cannot read it. Logging out deletes the cookie and redirects to `/login`.
- Route protection runs in `proxy.ts` using `jose`'s `createRemoteJWKSet` to fetch the backend's public key from `/.well-known/jwks.json` and verify the RS256 JWT signature before protected pages render, redirecting unauthenticated requests to `/login` (and already-authenticated users away from `/login` and `/register`).
- Authenticated server-side API calls go through an `apiFetch` helper (`app/lib/api.ts`) that reads the `token` cookie and attaches it as an `Authorization: Bearer <token>` header.

**Note:** similar to the backend, the frontend auth flow was adapted from my past [Next.js project](https://github.com/aryobarzan/photo-classification-nextjs), with several changes for this project:

- Switched `proxy.ts` from a static `JWT_PUBLIC_KEY` env var (`importSPKI`) to `createRemoteJWKSet` against FastAPI's `/.well-known/jwks.json`, so no manual public-key copying is required.
- Gated the cookie `Secure` flag on `COOKIE_SECURE=true` instead of `NODE_ENV === "production"`, so local plain-HTTP Docker testing works.
- Removed role/admin logic (`role` in response schemas, `isAdmin()` in `session.ts`, and admin dashboard/profile routes), simplifying `getUser()` to return a plain username string (`string | null`).
- Updated auth calls from `/users/*` to `/auth/*` and dropped unused packages (`i18n-iso-countries`, `swr`).
- Removed top-level `process.env` throws in `app/lib/config.ts` and `proxy.ts` (falling back safely at build time) so `next build` succeeds cleanly inside Docker without requiring runtime environment variables.

### UI & Frontend Architecture

- **Material Design 3 & typography (`app/globals.css`, `app/components.css`):** Built around a custom [Material Design 3](https://m3.material.io/) light-theme token layer paired with reusable component primitives (connected `.chip-group` option controls, `.run-card` lists, `.workbench-card` / `.workbench-dropzone` surfaces) and the fonts `Google Sans` + tabular `Google Sans Code` for aligned numeric columns.
- **Next.js 16 & React 19 patterns:** Uses Next.js 16 `cacheComponents` with `<Suspense>` streaming skeletons so page shells render immediately while API data loads, alongside React 19 `useActionState` for Server Action form submissions and `useEffectEvent` for stable modal and Cytoscape event handlers.
- **In-app statistical explainers (`InfoDialog.tsx`, `FdrInfoButton.tsx`):** Accessible modal dialogs (`role="dialog"`, `Escape` handling, focus restoration) placed right next to **Statistical Test**, **Data Scale**, and **FDR** explain Welch's t-test vs. Mann–Whitney U, log2 vs. linear fold-change formulas, and Benjamini–Hochberg correction in plain language.
- **Domain-aware client-side CSV guardrails & de-identification (`UploadForm.tsx`, `CsvDropzoneField.tsx`, `deidentify.ts`):**
  - Cross-file sample ID matching between `expression.csv` column headers and `annotations.csv` rows before submission.
  - Heuristic scale sanity checks warning when values `> 50` are marked as `log2` (likely unlogged linear counts) or when negative values are marked as linear.
  - Proactive warnings when `annotations.csv` contains extra metadata columns beyond `sample,group` or direct-identifier patterns in sample IDs (emails, SSN-like strings, DOB dates, MRN prefixes).
  - Optional **browser-side sample ID pseudonymization** toggle that rewrites sample IDs (`SAMP_001`, `SAMP_002`, …) consistently across both CSVs and strips extra annotation columns in browser memory before upload, with an optional local-only `sample_id_mapping.csv` key map download.
  - Data-governance reminder footnote prompting users to confirm permission before uploading sensitive datasets.

### CSV Input Formats

All CSV files are decoded with `utf-8-sig` (handling Excel UTF-8 BOM headers cleanly) and capped at 10 MB per upload. Sample simulated files are bundled in `sample_data/` (reproducible via `python sample_data/generate_sample_data.py`, `seed=1`, using [MSigDB v2026.2.Hs Human Hallmark gene sets](https://www.gsea-msigdb.org/gsea/msigdb/human/collections.jsp#H) based on Ensembl Release 116, Sep 2026 — [Liberzon et al., _Cell Syst._ 2015;1(6):417–425](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4707969/) — and [STRING-style confidence scores](https://string-db.org/help//getting_started/#data-settings)).

1. **Gene Expression Matrix (`expression.csv`)** — genes as rows (first column), sample IDs as columns:
   ```csv
   gene,CTRL_1,CTRL_2,TRTD_1,TRTD_2
   ABCA1,7.6582,7.9428,9.2662,9.3827
   ABI1,9.1204,8.8750,7.0112,6.9540
   ```
2. **Sample Annotations (`annotations.csv`)** — required columns `sample,group`, exactly 2 distinct groups with ≥ 2 samples per group:
   ```csv
   sample,group
   CTRL_1,control
   CTRL_2,control
   TRTD_1,treated
   TRTD_2,treated
   ```
3. **Gene–Gene Interactions (`interactions.csv`)** — required columns `gene_a,gene_b` plus an optional numeric `score` (e.g., STRING combined confidence score in `0.0–1.0`):
   ```csv
   gene_a,gene_b,score
   ABCA1,ABI1,0.803
   ABCA1,ATP5PO,0.728
   ```

### Statistical Methodology & Network Filtering

- **Reference group selection:** Recognizable control aliases (`control`, `ctrl`, `untreated`, `vehicle`, `normal`, `wt`, case-insensitive) are automatically selected as `group_a` (baseline) so positive `log2_fold_change` means up-regulated in `group_b`. Otherwise groups sort alphabetically (and can be overridden via `reference_group`).
- **Fold change (`is_log2` toggle):**
  - `is_log2 = true` (default): `mean(group_b) - mean(group_a)`.
  - `is_log2 = false` (linear scale, non-negative values): `log2((mean(group_b) + 1e-6) / (mean(group_a) + 1e-6))`.
- **Significance testing:**
  - **Welch's t-test** (`welch_t`, default): Parametric two-sample t-test (`equal_var=False`), robust to unequal group variances.
  - **Mann–Whitney U** (`mann_whitney`): Non-parametric two-sided rank test, robust to non-normal distributions and outliers.
  - Zero-variance / constant genes are handled safely: `p = 1.0` when identical across groups and `p = 0.0` under Welch's t-test for distinct constant levels.
- **Multiple testing correction:** **Benjamini–Hochberg FDR** (`statsmodels.stats.multitest.multipletests(..., method="fdr_bh")`), producing `adjusted_p_value` (`padj`).
- **Interaction network:** Filters stored or newly uploaded edges to pairs where both genes meet `padj <= padj_threshold` and `|log2FC| >= lfc_threshold` (plus optional `min_score`), deduplicates undirected edges (retaining max score), drops self-loops, and renders in [Cytoscape.js](https://cytoscape.org/) with blue → neutral → red `log2FC` coloring. Sample runs preload `sample_data/interactions.csv` automatically, and uploaded edge lists are persisted on the run so thresholds can be adjusted without re-uploading.

### Database

A lightweight **SQLite** database is used for storage (`users`, `analysis_runs`, and `audit_events`), stored as a _.db_ file inside the backend itself (`./data/omisearch.db`). Raw expression, annotation, and optional interaction CSVs alongside serialized JSON results are stored on `AnalysisRun` so runs and networks can be re-evaluated with different options without re-uploading. The forward-looking alternative would be a dedicated PostgreSQL database hosted as a separate Docker service, though given the scope of this project, that would be overkill. My past [FastAPI project](https://github.com/aryobarzan/photo_classification-fastapi), from which I am re-using the authentication and user schema code, relied on a PostgreSQL database.

- **Concurrency & integrity PRAGMAs (`database/session.py`):** Every pooled SQLite connection executes `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA busy_timeout=5000`, and `PRAGMA foreign_keys=ON` via SQLAlchemy's `connect` event listener, allowing concurrent reads/writes across FastAPI worker threads and enforcing `ON DELETE CASCADE`.
- **Per-user data isolation (`routes/analysis.py`):** Every `/analyses/*` query scopes by `user_id` and returns `404` (rather than `403`) when requesting another user's run ID, preventing account-level resource enumeration.
- **Non-destructive network updates (`routes/analysis.py`):** Replacement `interactions.csv` uploads are parsed and validated before saving, ensuring a malformed upload (`400 Bad Request`) never overwrites a previously persisted valid network.
- **De-identification & data minimization (`analysis/deidentify.py`, `routes/analysis.py`):** Uploaded `annotations.csv` files are minimized on ingest to retain only `sample,group`, thus discarding any extra clinical columns before SQLite persistence (recomputing `annotations_sha256` against the minimized bytes) and logging count-only warnings if sample IDs match direct-identifier patterns.
- **Data integrity & provenance (`GET /analyses/{id}/manifest`, `InputChecksumsCard.tsx`):** The SHA-256 checksum of each ingested CSV (expression, annotations, interactions) is stored alongside each analysis run and displayed at the bottom of each analysis detail page. Users can also export a one-click **`manifest.json` provenance record** (inspired by [IEEE 2791-2020 BioCompute Objects](https://docs.biocomputeobject.org/)) containing input/output SHA-256 digests (`results_sha256`), exact statistical parameters and fold-change formula, UTC timestamps, and runtime Python/scientific library versions (`numpy`, `pandas`, `scipy`, `statsmodels`, `fastapi`).
- **Append-only audit trail & run erasure (`models/audit.py`, `GET /analyses/{id}/audit`, `DELETE /analyses/{id}`, `AuditTrailCard.tsx`):** Records security and data-lifecycle events (`auth.register`, `auth.login_success`, `auth.login_failed`, `analysis.upload`, `analysis.run`, `analysis.network_build`, `analysis.manifest_export`, `analysis.delete`) with truncated SHA-256 client IP hashes. Users can inspect a run's timeline in the collapsible **Audit Trail** card or permanently erase a run via **Delete Run** (with the `analysis.delete` audit entry preserved).
- **Sliding-window rate limiting (`core/rate_limit.py`):** Thread-safe in-memory per-IP (`/auth/*`, default `10/min`) and per-user (`/analyses/upload`, `/sample`, `/run`, default `20/min`) limits returning `429 Too Many Requests` with `Retry-After`, `X-RateLimit-Limit`, and `X-RateLimit-Remaining` headers.

### Testing

#### Backend

The `pytest` package runs both pure-Python analysis unit tests and FastAPI integration tests (backed by isolated per-test SQLite databases) without requiring Docker:

```bash
cd backend
uv run pytest -v
```

Test coverage (**48 tests** across `backend/tests/analysis/` and `backend/tests/api/`):

- **Analysis unit tests (`backend/tests/analysis/` — 35 tests):**
  - **DGE (`test_dge.py`, 19 tests):** Welch's t-test, Mann–Whitney U, constant/zero-variance genes, linear-scale `log2FC` with pseudocount, Benjamini–Hochberg FDR vs. `statsmodels`, control-alias ordering & `reference_group` override, 13 `DGEValidationError` cases, and `sample_data/` integration.
  - **Interaction Network (`test_network.py`, 12 tests):** Threshold filtering, undirected edge deduplication (max score), self-loop removal, `include_isolated`, `min_score`, 2-column edge lists without `score`, 7 `NetworkValidationError` cases, and `sample_data/` monotonic pruning.
  - **De-identification (`test_deidentify.py`, 4 tests):** Extra clinical column stripping, byte-exact preservation of clean `sample,group` CSVs, pass-through on missing required columns, and direct-identifier sample ID heuristics.
- **API integration tests (`backend/tests/api/` — 13 tests):**
  - `test_auth.py`: `/health`, `/.well-known/jwks.json`, seeded `demo` login, registration, `409` duplicate conflict, `401` invalid credentials & unauthenticated guards.
  - `test_analyses.py`: CSV upload, annotation column minimization, DGE run & Mann–Whitney re-run, summary list vs. detail results, `GET /analyses/{id}/manifest` provenance export, `auto_run` validation, failed pending runs, and cross-user `404` isolation.
  - `test_audit.py`: Auth & analysis lifecycle audit events (hashed IP verification), `GET /analyses/{id}/audit`, cross-user `404` isolation, and `DELETE /analyses/{id}` preserving append-only audit records.
  - `test_network_api.py`: `POST /analyses/sample` (preloaded `has_interactions`) + `POST /analyses/{id}/network` (building from preloaded/persisted edge lists, custom edge upload, threshold-only re-runs, and non-destructive `400` error cases).
  - `test_rate_limit.py`: Sliding-window `429 Too Many Requests`, `Retry-After`, and `X-RateLimit-Remaining` enforcement per IP on `/auth/*` and per user on `/analyses/*`.

#### Frontend

```bash
cd frontend
pnpm lint && pnpm build
```

Both the backend test suite and frontend lint/build run automatically on every push and pull request via GitHub Actions, with the jobs defined in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

### Environment Variables

All environment variables are optional and have defaults so `docker compose up --build` works without requiring an `.env` file:

| Variable                         | Service  | Default                                                          | Fallback Behavior                                         | Purpose                                                                               |
| -------------------------------- | -------- | ---------------------------------------------------------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| `DATABASE_URL`                   | Backend  | `sqlite:///./data/omisearch.db`                                  | static default (file/folder created on startup)           | SQLAlchemy database connection URL                                                    |
| `JWT_PRIVATE_KEY_PATH`           | Backend  | _N/A_                                                            | ephemeral RSA-2048 keypair generated in memory on startup | Optional path to a persistent RSA private key PEM file for RS256 signing              |
| `DEMO_USERNAME`                  | Backend  | `demo`                                                           | static default (empty disables seeding)                   | Username of the demo account seeded on startup                                        |
| `DEMO_PASSWORD`                  | Backend  | `demo1234`                                                       | static default (empty disables seeding)                   | Password of the demo account seeded on startup                                        |
| `SAMPLE_DATA_DIR`                | Backend  | `../sample_data` (local) / `/sample_data` (Docker)               | static default                                            | Directory containing bundled `expression.csv`, `annotations.csv`, `interactions.csv`  |
| `RATE_LIMIT_AUTH_PER_MINUTE`     | Backend  | `10`                                                             | static default (`<= 0` disables)                          | Per-IP sliding-window limit per minute on `/auth/login` and `/auth/register`          |
| `RATE_LIMIT_ANALYSIS_PER_MINUTE` | Backend  | `20`                                                             | static default (`<= 0` disables)                          | Per-user sliding-window limit per minute on `/analyses/upload`, `/sample`, and `/run` |
| `API_URL`                        | Frontend | `http://backend:8000` (Docker) / `http://localhost:8000` (local) | static default                                            | Base URL used by Next.js server code and `proxy.ts` to reach FastAPI                  |
| `COOKIE_SECURE`                  | Frontend | `false`                                                          | static default                                            | Set to `true` when serving over HTTPS to mark the `token` cookie as `Secure`          |

## Miscellaneous

### Backend (FastAPI)

FastAPI backend project was set up under `/backend`, with the 3rd-party packages defined in `requirements.in`. To ensure exact version pinning, `requirements.txt` was generated from `requirements.in` using `uv pip compile backend/requirements.in -o backend/requirements.txt --universal --generate-hashes`:

- `--universal`: ensure compatibility for all platforms (Windows, Linux, macOS)
- `--generate-hashes`: record SHA-256 package hashes in `requirements.txt` so `pip` verifies downloaded wheels/archives during install

### Frontend (Next.js)

Next.js project was created under `/frontend` using the official project scaffolder, specifically:

```bash
pnpm create next-app@16 frontend --ts --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-pnpm --yes
```

- `--app`: use the modern app router approach
- `--use-pnpm`: use pnpm as the package manager

A few packages were then manually updated from the default ones, specifically:

- `typescript`: ^5 -> ^6.0.3
- `@types/node`: ^20 -> ^24.19.2
- `eslint`: 9.39.5 -> ^10.16.0

### Other

- The base Docker images (`python:3.15-slim` and `node:24-alpine`) are pinned in each `Dockerfile` by their immutable SHA-256 manifest digests, fetched via `docker buildx imagetools inspect <image-name:image-version> --format "{{.Manifest.Digest}}"`.
- `.gitignore` was created via [https://www.toptal.com/developers/gitignore](https://www.toptal.com/developers/gitignore) for the languages/frameworks `python` and `nextjs`.

## Screenshots

Screenshots of the various pages of the frontend app can be found under [screenshots](/screenshots/)!
