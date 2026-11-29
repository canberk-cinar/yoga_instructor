# Backend Implementation Plan — Phase by Phase

> **Date:** 2026-11-30 · **Related documents:** `ARCHITECTURE.md` (structure), `../plan.md` (overall design: agent, guardrails, KVKK)
> **Rule:** A phase is not closed until every exit criterion is met. At the end of each phase, tests are green, `alembic check` is clean, and a commit is made.

## Overview

| Phase | Topic | Output | Estimate | Status |
|---|---|---|---|---|
| 0 | Skeleton | Working FastAPI + Postgres + Alembic + test setup | — | ✅ Done |
| 1 | Ingestion I: parsing + figures (no DB) | JSON + labeled figure PNGs, no DB writes | 3–4 days | ✅ Done |
| 2 | Ingestion II: chunking + DB writes | 72 PDFs → `chunks`, `assets`, `chunk_assets` | 3–4 days | ⏳ Next |
| 3 | Read API + lexical search | `/documents`, `/chunks`, `/assets`, `/search` (FTS) | 2–3 days | |
| 4 | Gold set v0 + lexical baseline | Measurable retrieval (Recall@k, MRR) | 2–3 days | |
| 5 | **Embedding service** | pgvector, model selection, backfill, semantic search | 4–5 days | |
| 6 | Hybrid search + reranker | RRF + bge-reranker, measured improvement | 3–4 days | |
| 7 | Glossary + Turkish query bridge | TR query → EN corpus | 3–4 days | |
| → | `../plan.md` Phase 3+ | Agent (LangGraph), guardrails, safety | — | |

Phases are sequential. One exception: **labeling** for the Phase 4 gold set can start in parallel once Phase 2 is done.

---

## Phase 0 — Skeleton ✅

**Done**
- [x] Folder layout (`ARCHITECTURE.md §3`)
- [x] `src/config.py`: `YOGA_`-prefixed settings, `.env` / `.env.example`
- [x] `src/database/`: async engine, session handling, naming convention
- [x] ORM models: `sources`, `documents`, `chunks` (FTS generated column + GIN), `assets` (labels + GIN, `source_figure` visibility constraint), `chunk_assets`
- [x] Alembic (async), initial migration; upgrade → downgrade → upgrade verified
- [x] `src/core/`: logging, error contract (`{"error": {...}}`), lifespan
- [x] `/api/v1/health`, `/api/v1/health/ready` (DB, extensions, migration revision)
- [x] `X-Admin-Token` dependency (`require_admin`)
- [x] Test setup: the `yoga_test` DB is migrated from scratch every session; 7 tests
- [x] `.gitignore`: `backend/data/`, `backend/out/`, `backend/storage/`, `.env`

**Manual step (required before Phase 5, can be done now)**
- [ ] `sudo pacman -S pgvector`

**Commands**
```bash
cd backend
.venv/bin/alembic upgrade head
.venv/bin/python -m pytest -q
.venv/bin/uvicorn main:app --workers 1 --reload
```

---

## Phase 1 — Ingestion I: parsing + figures (no DB) ✅

**Goal:** extract clean text blocks, labeled figure crops and muscle labels from every PDF. **No DB writes** in this phase.

**Tasks**
- [x] Add `pdfplumber` to `requirements.txt`
- [x] `ingestion/manifest.py`: folder → `posture_group` mapping; book page from file name (`046_...` → 46); source info (`source_id`, license, attribution)
- [x] `ingestion/layout.py` (planned as `parse.py`): per-page text lines + font/size/colour + bbox (pdfplumber), raster image bboxes, teal frames, leader segments; `ingestion/geometry.py` for box math
- [x] `ingestion/figures.py`
  - [x] Figure region = image bbox ∪ label words over/next to the image ∪ leader lines
  - [x] Merge label words into lines → `labels[]` (e.g. `"Tensor fascia lata"` across two lines becomes one label)
  - [x] Render the region at 300 DPI with pypdfium2 → `storage/assets/<sha[:2]>/<sha>.png`
  - [x] **Remove** label words from the body text (so they do not pollute chunks)
  - [x] Boxed info figures (e.g. the Tadasana foot figure): keep the caption separately
- [x] `ingestion/cli.py`: `python -m src.ingestion.cli parse <path> [--out out/parse] [--dpi 300]` (`parse` never writes to the DB, so no `--dry-run` flag is needed; `--dry-run` moves to `ingest` in Phase 2)
- [x] `ingestion/render.py` + `ingestion/pipeline.py`: 300 DPI region render, foreign text masked white, content-addressed PNGs
- [x] Report: pages, figures and labels per file; figures without labels; empty pages

**Start with two files, then the whole corpus:** `046_Vrksasana_Tree_Pose.pdf`, `034_Tadasana_Mountain_Pose.pdf`

**Tests**
- [x] Unit: label merging, bbox union, file name → page parsing
- [x] Integration: a hand-made, copyright-free one-page fixture PDF (`tests/fixtures/make_pdf.py`)

**Exit criteria**
- [x] All 13 muscle labels of the main Vrksasana figure (p. 46) are in `labels[]` and none of them remain in the body text
- [x] All 72 files are processed without errors; total time and peak RAM are in the report
- [x] 10 random figure crops checked by eye (no clipped labels, no neighboring text)

---

**Result (2026-11-30, full corpus)**

| Metric | Value |
|---|---|
| Files | 72 / 72 parsed, 0 failures |
| Pages | 204 |
| Figures | 232 (91 without labels — checked: plain pose drawings and diagrams) |
| Labels | 733 |
| Captions attached | 87 |
| Warnings | 3 (intro captions "Figure 1.12", "1.16", "2.15" not attached — known gap) |
| Time / peak RAM | 26–31 s / ~280 MB |
| PNG size | ~32 MB at 300 DPI |

**Design changes vs. the plan**
- Docling is not used in the parsing path: the book's layout is uniform and pdfplumber gives fonts, colours and vector objects directly, without running layout models (Docling was not benchmarked on this corpus). Docling stays in `src/eval/`.
- Labels are told apart by **colour + size + leader lines**, not size alone (captions, running heads and sidebars are also 9 pt).

## Phase 2 — Ingestion II: chunking + DB writes

**Goal:** turn Phase 1 output into structured chunks and write them to the DB idempotently.

**Tasks**
- [ ] `ingestion/chunkers/pose.py`: heading-based parser
  - [ ] Header block: Sanskrit name, English name, pronunciation, etymology → pose metadata (not a chunk)
  - [ ] Sections: `Classification and Level`, `Key Structures`, `Joint Actions`, `Working`, `Lengthening`, `Notes`, `Breathing`, `Cautions` → one chunk each
  - [ ] `"<Pose> Variation"` headings → `variation` field; sections start over
  - [ ] Strip `(continued)` markers and page numbers; merge sections that cross page boundaries
  - [ ] `Cautions` → `safety_critical=true`
  - [ ] `content_for_embedding` = `"{asana_sanskrit} ({asana_en}) — {variation} — {section}: {content}"`
- [ ] `ingestion/chunkers/prose.py`: heading + paragraph chunking for the introduction and chapter intros (target 300–500 tokens, 10–15% overlap)
- [ ] Figure ↔ chunk links: `illustrates` for chunks of the same pose/variation; `caption_of` for captioned figures
- [ ] `ingestion/writer.py`: upsert in a single transaction; `chunk_id` = uuid5; document dedup by sha256; old rows become `superseded` when the pipeline version changes
- [ ] CLI: `ingest <path> [--dry-run]`; a `seed-source` command that creates the `sources` row
- [ ] Ingestion report: chunk count, section distribution, token histogram, `safety_critical` count, unlinked figures

**Tests**
- [ ] Unit: section parser (with fixture text), uuid5 stability
- [ ] Integration: ingest the same file twice → row counts unchanged (idempotent)

**Exit criteria**
- [ ] Each of the 65 pose files has at least a `Classification`, a `Working` and (if present) a `Cautions` chunk
- [ ] The number of unlinked figures is in the report, each with a reason
- [ ] Re-ingestion is idempotent
- [ ] `psql` check: `SELECT section, count(*) FROM chunks GROUP BY 1` gives a sensible distribution

---

## Phase 3 — Read API + lexical search

**Goal:** make ingested data inspectable and searchable through the API.

**Tasks**
- [ ] `repositories/`: `document_repo`, `chunk_repo` (filtered list, pagination), `asset_repo`
- [ ] `services/`: `chunk_service`, `asset_service`, `search_service` (`lexical` only for now)
- [ ] `api/schemas/`: DTOs (ORM objects never leak out)
- [ ] Routers (`ARCHITECTURE.md §6`): `/documents`, `/chunks`, `/assets/{id}`, `/assets/{id}/file`, `POST /search`
- [ ] FTS query: `websearch_to_tsquery('english', …)` + `ts_rank_cd`; filters: `posture_group`, `asana`, `section`, `safety_critical`
- [ ] `/assets/{id}/file`: path traversal protection (the resolved path must stay under `storage_dir`)

**Tests**
- [ ] API: happy path + 401 (no token) + 404 for every endpoint
- [ ] Search: `"psoas"` → a Vrksasana chunk in the top 5

**Exit criteria**
- [ ] Every endpoint tried by hand via `/docs` (Swagger)
- [ ] Tests green

---

## Phase 4 — Gold set v0 + lexical baseline

**Goal:** set up measurement before moving to embeddings, so their improvement shows up as numbers.

**Tasks**
- [ ] `eval/datasets/gold_v0.jsonl`: 60–100 questions, each with the correct `chunk_id`s
  - [ ] Mix: 40% Turkish, 60% English; pose names, muscle names, safety (`Cautions`), breathing, anatomy
  - [ ] Examples: "Ağaç duruşunda hangi kaslar çalışır?", "Which poses should people with vertigo be careful with?"
- [ ] `eval/runners/retrieval_eval.py`: Recall@5, Recall@10, MRR; parameterized by mode and filters
- [ ] Report file: `eval/reports/<date>_<mode>.json`

**Exit criteria**
- [ ] Lexical baseline numbers recorded (Turkish questions are expected to score low — the motivation for Phase 7)

---

## Phase 5 — Embedding service

**Goal:** vectorize chunks and add semantic search while staying within this machine's RAM limit (~2.8 GB free).

**Prerequisite:** `pgvector` installed (`sudo pacman -S pgvector`), `/health/ready` → `"vector": true`

**Tasks**
- [ ] **Model benchmark** (extend `src/eval/text_embedding.py`), on the gold set with RAM measurement:

  | Candidate | Dim | Note |
  |---|---|---|
  | bge-m3 fp32 | 1024 | Reference; ~2.3 GB RAM, borderline |
  | bge-m3 ONNX int8 | 1024 | ~0.7 GB; recall loss to be measured |
  | Qwen3-Embedding-0.6B | 1024 | Alternative |
  | multilingual-e5-large-instruct | 1024 | Alternative |

  Decision criteria: Recall@10 on Turkish questions, then RAM, then query latency. The decision is recorded under `docs/adr/`.
- [ ] `embeddings/base.py`: `EmbeddingProvider` Protocol (`ARCHITECTURE.md §7.1`)
- [ ] `embeddings/<chosen>.py` + `registry.py`; the model is loaded once in `lifespan` when `embedding_enabled=true`
- [ ] Migration 0002: `CREATE EXTENSION vector`, `chunk_embeddings` table with `model` + `posture_group` columns, HNSW index (`m=16, ef_construction=64`, cosine)
- [ ] `embeddings/cli.py backfill --model <tag>`: writes missing embeddings in batches of 8, resumable, prints progress
- [ ] `search_service`: `mode="semantic"`; query embedding via `run_in_threadpool`; `/health/ready` now treats `vector` as required
- [ ] Measure semantic results on the gold set

**Exit criteria**
- [ ] Every active chunk has an embedding (counts match)
- [ ] Semantic search beats lexical on Recall@10 (especially for Turkish questions)
- [ ] With API + model + Postgres running together, the system does not swap (check with `free -h`)
- [ ] Query latency p95 < 500 ms (CPU)

---

## Phase 6 — Hybrid search + reranker

**Tasks**
- [ ] `mode="hybrid"`: top 50 from lexical and semantic each → RRF (k=60) → dedupe
- [ ] `bge-reranker-v2-m3` (or a lighter alternative) reranks the top 20; RAM budget measured as in Phase 5
- [ ] Parent-child: the matched chunk is returned with the pose's header metadata
- [ ] Eval: comparison table for lexical / semantic / hybrid / hybrid+rerank

**Exit criteria**
- [ ] Hybrid+rerank is measurably better than semantic; otherwise the reranker is disabled and the decision is recorded

---

## Phase 7 — Glossary + Turkish query bridge

**Tasks**
- [ ] `glossary`, `glossary_aliases` tables (`../plan.md §4.2`); Sanskrit / IAST / EN / TR names for the 65 poses
- [ ] Muscle name dictionary: list collected from `assets.labels` + TR equivalents
- [ ] Query preprocessing: detect TR pose/muscle names via the glossary → add EN/Sanskrit terms to filters and the query
- [ ] Migration: `chunks.asana_sanskrit` → `asana_name[]` (glossary FK)
- [ ] Eval: improvement on Turkish questions vs. Phase 6

**Exit criteria**
- [ ] "Ağaç duruşu" and "Vrksasana" queries return the same chunks
- [ ] Recall@10 for Turkish questions is close to English questions

---

## Afterwards: merging with `../plan.md`

Once these phases are done, the retrieval layer is ready. Next steps follow the design document: LLM abstraction layer → LangGraph flow → contraindication engine and guardrails (`Cautions` chunks become the raw source of the rule table here) → illustration layer (`assets.labels` → `highlight_muscles[]`).

## Open decisions

| # | Decision | Needed by |
|---|---|---|
| D1 | `sources` row: book title, license, attribution text | Start of Phase 2 |
| D2 | Embedding model | After the Phase 5 benchmark |
| D3 | Keep the reranker? | End of Phase 6 |
| D4 | Who labels the gold set, and how many questions | Start of Phase 4 |
