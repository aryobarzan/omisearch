## Main design decisions

- **Frictionless input & validation:** Targeting non-coder researchers, dashed CSV cards (required expression/annotations; optional interactions) support drag-and-drop, browsing, raw text toggle, or `Tab`-focus direct paste. Browser validation catches missing columns, duplicate IDs, replicate shortages, sample or scale mismatches, and invalid numbers before submission.
- **Consistent UI:** Follows Google's **Material Design 3** via reusable tokens (`globals.css`, `components.css`) and the monospaced font `Google Sans Code` for numbers, with in-app statistical explainer dialogs, sortable/filterable results, CSV export, and a one-click Quick-Start sample (MSigDB Hallmark symbols + STRING-style edges) that populates both DGE results and a **Cytoscape.js** network.
- **Zero-config stack:** FastAPI + SQLite and Next.js start with `docker compose up --build`. Authentication uses Argon2 and RS256 JWTs (ephemeral startup keypair, no `.env` needed, with refresh/reset tokens omitted to keep focus on analysis and not on auth infrastructure).
- **Decoupled, extensible backend:** Pure-Python analysis (`backend/analysis/`) is isolated for testing (38 `pytest` tests covering CSV edge cases). SQLAlchemy abstracts storage for an easy swap to PostgreSQL, and persisting raw CSVs (including `interactions_csv`) lets users adjust network thresholds without re-uploading.

## Statistical tests & Multiple-testing correction

- **Welch's t-test (default) & Mann–Whitney U:** Welch's parametric test runs on log2 expression values without assuming equal variances, keeping solid power at small replicate counts. On the other hand, Mann–Whitney U offers a rank-based option for skewed data or outliers. Users toggle pre-logged (`mean_b − mean_a`) vs. linear (`log2((mean_b + ε) / (mean_a + ε))`) scale, with auto-detected control baselines and constant genes handled safely.
- **Benjamini–Hochberg (BH) FDR:** Coming from a non-bioinformatics background, I researched multiple-testing correction via an explainer ([YouTube](https://www.youtube.com/watch?v=L3nlGfSyHV0)) and confirmed BH is standard in DGE: testing hundreds of genes inflates false positives, and BH controls the **False Discovery Rate** (expected false-positive share, default `padj ≤ 0.05`).

## Areas for improvement

- **Methods & visualizations:** Research alongside domain users which additional statistical models and plots/graph views best serve real lab workflows before implementing them.
- **Gene context, testing & scale:** Link gene symbols in the table/inspector to public resources (e.g., MSigDB), add Playwright E2E tests in CI, add background workers + PostgreSQL migrations for larger datasets, and replace the in-memory sliding-window rate limiter (`core/rate_limit.py`), e.g., with Redis when scaling to multiple backend nodes.

## Tools & code reuse

- **Prior code:** Adapted JWT auth and Docker setup from my past [FastAPI](https://github.com/aryobarzan/photo_classification-fastapi) and [Next.js](https://github.com/aryobarzan/photo-classification-nextjs) projects, and derived color tokens with Google's [Material Theme Builder](https://material-foundation.github.io/material-theme-builder/) (from past mobile work).
- **AI assistance:** Used Google Gemini models for unit tests, input validation, and complex UI components like the CSV drag-and-drop card and the Cytoscape integration. I used this project to test newer Gemini 4 models, having used Claude Code in the past. I always do a planning step with the model before starting with the code generation, with the latter done in small steps so I can inspect every code segment and iterate upon it myself if need-be.
