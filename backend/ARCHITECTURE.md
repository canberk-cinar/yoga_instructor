# Backend Architecture — FastAPI + PostgreSQL (pgvector)

> **Status:** v1 — skeleton in place (see `plan.md`, Phase 0) · **Date:** 2026-11-30 · **Scope:** API skeleton, database layer, wiring ingestion into the backend, the slot reserved for the embedding service.
> Relation to `../plan.md` (design document): the tables here are the **Phase 0–1 subset** of the schema in `../plan.md §4.2`. Glossary, safety rules, translation, memory and the agent (LangGraph) are out of scope for this document and will be added on top of the same skeleton later.

---

## 1. Constraints (the facts that shape the design)

| Constraint | Value | Effect on design |
|---|---|---|
| CPU | i5-8265U, 4 cores / 8 threads | Heavy work (ingestion, embedding) runs outside the API process or in a threadpool |
| RAM | 7.6 GB, ~2.8 GB free at runtime | **Single uvicorn worker** (each worker loads its own model copy). Postgres settings kept small |
| GPU | MX250, 2 GB | Not used; everything runs on CPU |
| Postgres | Local install, 18.7, running | Docker is off, so **native Postgres** is used. Databases: `yoga`, `yoga_test` (owner: `yoga`). `pgvector` is **not installed** (`sudo pacman -S pgvector`), so `chunk_embeddings` arrives with a separate migration in Phase 5 |
| Corpus | 72 PDFs, 204 pages, ~260 figures | A single node is plenty; all data stays within a few hundred MB |

---

## 2. Layered architecture

```mermaid
flowchart TB
    subgraph Client["Client"]
        C["Web UI / curl / tests"]
    end

    subgraph API["FastAPI process (uvicorn, 1 worker)"]
        R["api/routers<br/>HTTP, validation, DTOs"]
        S["services<br/>business logic"]
        RP["repositories<br/>SQL queries"]
        EP["embeddings<br/>EmbeddingProvider (later)"]
    end

    subgraph CLI["CLI processes (independent of the API)"]
        ING["ingestion<br/>PDF → chunks + figures"]
        EMB["embedding backfill (later)"]
    end

    subgraph Storage["Storage"]
        PG[("PostgreSQL 18<br/>+ pgvector, pg_trgm, unaccent")]
        FS[("storage/assets/<br/>figure PNGs")]
    end

    C --> R --> S --> RP --> PG
    S -. query embedding .-> EP
    ING --> PG
    ING --> FS
    EMB --> EP
    EMB --> PG
    R -. file serving (admin) .-> FS
```

**Layer rules:**

| Layer | Responsibility | Does not |
|---|---|---|
| `api/routers` | Endpoints, Pydantic DTOs, auth dependencies, HTTP status codes | Write SQL or return ORM objects |
| `services` | Workflow, combining repositories, transaction boundaries | Know about HTTP (no `Request`, no `HTTPException`) |
| `repositories` | Queries for one table/aggregate (ORM + raw SQL) | Contain business rules |
| `database/models` | SQLAlchemy ORM definitions | Contain logic |
| `ingestion`, `embeddings` | Heavy, CPU-bound work | Run synchronously inside an API request |

**Why ingestion is a CLI, not an HTTP endpoint:** parsing and rendering 204 pages is CPU-heavy (~26 s and ~280 MB peak RAM for the whole corpus, measured). Inside the API process it would block the single worker. A one-off, repeatable command (with `--dry-run`) is safer. If needed later, `POST /admin/ingest` becomes a thin wrapper that only triggers a background job.

---

## 3. Folder layout

The existing `backend/src/` layout is kept (instead of the `src/yoga_instructor/` package name in `../plan.md §11`). New items are marked with `+`.

```
backend/
├── main.py                      # uvicorn entry point: from src.app import create_app
├── requirements.txt
├── .env / .env.example        + # .env is not committed
├── alembic.ini                +
├── migrations/                + # Alembic (async env.py)
│   └── versions/
├── data/                        # source PDFs — NOT COMMITTED (copyright)
├── out/                         # intermediate output (out/parse/: Phase 1 JSON + PNGs) — not committed
├── storage/                   + # generated files — not committed
│   └── assets/<sha256[:2]>/<sha256>.png
├── src/
│   ├── app.py                 + # create_app(): routers, lifespan, middleware
│   ├── config.py                # Settings (pydantic-settings)
│   ├── core/                  +
│   │   ├── logging.py
│   │   ├── errors.py            # domain errors → HTTP mapping
│   │   └── lifespan.py          # open/close DB engine, (later) load embedding model
│   ├── database/
│   │   ├── base.py            + # DeclarativeBase + naming convention
│   │   ├── session.py         + # async engine, async_sessionmaker, session_scope()
│   │   └── models/
│   │       ├── source.py      +
│   │       ├── document.py    +
│   │       ├── chunk.py       +
│   │       ├── asset.py       + # assets + chunk_assets
│   │       ├── enums.py       + # collection, posture_group, doc_status, asset_kind
│   │       └── (embedding.py)   # chunk_embeddings — Phase 5, once pgvector is installed
│   ├── repositories/          +
│   │   ├── chunk_repo.py
│   │   ├── document_repo.py
│   │   └── asset_repo.py
│   ├── services/              +
│   │   ├── chunk_service.py
│   │   ├── asset_service.py
│   │   └── search_service.py    # now: FTS. Later: vector + hybrid (RRF)
│   ├── api/                   +
│   │   ├── deps.py              # get_session, get_settings, require_admin
│   │   ├── schemas/             # Pydantic DTOs (separate from ORM)
│   │   └── routers/
│   │       ├── health.py
│   │       ├── documents.py
│   │       ├── chunks.py
│   │       ├── assets.py
│   │       └── search.py
│   ├── ingestion/             +
│   │   ├── cli.py               # python -m src.ingestion.cli parse data/   (Phase 2: ingest)
│   │   ├── manifest.py          # folder → posture_group, file name → book page
│   │   ├── geometry.py          # BBox math (top-left origin, PDF points)
│   │   ├── layout.py            # pdfplumber page → text lines/roles, images, frames, segments
│   │   ├── figures.py           # figure region, label grouping, caption blocks
│   │   ├── render.py            # pypdfium2 300 DPI region render + masking, content-addressed PNG
│   │   ├── pipeline.py          # PDF → ParsedDocument (JSON), no DB access
│   │   ├── chunkers/            # Phase 2
│   │   │   ├── pose.py          # pose pages: heading-based section chunks
│   │   │   └── prose.py         # introduction / chapter intros
│   │   └── writer.py            # Phase 2: idempotent DB writes (upsert, sha256)
│   ├── embeddings/            + # INTERFACE ONLY FOR NOW (§7)
│   │   ├── base.py              # EmbeddingProvider Protocol
│   │   └── registry.py
│   └── eval/                    # existing (text_embedding.py, image_embedding.py)
└── tests/                     +
    ├── unit/
    └── integration/             # against a real Postgres (separate test DB)
```

---

## 4. Database layer

### 4.1 Technical choices

| Topic | Choice | Rationale |
|---|---|---|
| Driver | **SQLAlchemy 2.x async + asyncpg** | Natural fit for async FastAPI; asyncpg is the fastest Postgres driver |
| Session | One `AsyncSession` per request (`Depends(get_session)`), `expire_on_commit=False` | Transaction boundary lives in the service layer |
| Migrations | **Alembic** (async `env.py`, autogenerate + manual review) | Traceable schema changes; pgvector/FTS/partial indexes written by hand |
| Vector type | `pgvector` Python package (`Vector(1024)`) | Usable directly as an ORM column type |
| Connection pool | `pool_size=5, max_overflow=5` | More is pointless with a single worker |
| Raw SQL | Complex queries such as hybrid search use `text()` inside repositories | Hard and unreadable to express with the ORM |

### 4.2 Phase 1 tables (subset of `../plan.md §4.2`)

```mermaid
erDiagram
    sources ||--o{ documents : "has"
    documents ||--o{ chunks : "split into"
    documents ||--o{ assets : "contains"
    chunks ||--o{ chunk_assets : ""
    assets ||--o{ chunk_assets : ""
    chunks ||--o{ chunk_embeddings : "embedded as"
    chunks ||--o{ chunks : "parent"

    sources {
        text source_id PK
        text title
        collection_t collection
        text license_spdx
        text attribution
        bool is_approved
    }
    documents {
        uuid document_id PK
        text source_id FK
        text file_path "data/1_Ayakta/046_...pdf"
        text content_sha256
        text pipeline_version
        doc_status_t status
    }
    chunks {
        uuid chunk_id PK "deterministic"
        uuid document_id FK
        uuid parent_chunk_id FK
        text collection
        posture_group_t posture_group "1_Ayakta → standing"
        text asana_sanskrit
        text asana_en
        text section "Working, Cautions, ..."
        text_arr section_path
        int page_start
        int page_end
        text content
        text content_for_embedding
        bool safety_critical "Cautions → true"
        jsonb metadata
        tsvector fts "generated"
    }
    assets {
        uuid asset_id PK
        uuid document_id FK
        int page
        jsonb bbox
        text storage_path "storage/assets/ab/ab12...png"
        text sha256
        int width
        int height
        text_arr labels "Psoas major, Iliacus, ..."
        text caption
        text figure_class
        bool user_visible "source_figure → false"
    }
    chunk_assets {
        uuid chunk_id FK
        uuid asset_id FK
        text role
    }
    chunk_embeddings {
        uuid chunk_id FK
        text model "bge-m3@v1"
        vector embedding "1024"
    }
```

`chunk_embeddings` is shown for completeness; it is created in Phase 5.

**Deliberate deviations from `../plan.md`:**

| Topic | ../plan.md | This design | Why |
|---|---|---|---|
| Image storage | `assets.content BYTEA` | File on disk + `storage_path` and `sha256` in the DB | Keeps DB backups light; file serving and previews are simpler. BYTEA would also work at this scale; this is a preference |
| Figure labels | None | `assets.labels TEXT[]` (GIN index) | The vector muscle labels in the PDF are exact data and feed glossary/muscle mapping directly |
| Pose fields | `asana_name TEXT[]` (glossary FK) | Plain `asana_sanskrit`, `asana_en` in Phase 1 | The glossary table does not exist yet; migrate to `asana_name[]` when it does |
| Collection | `practice / health_evidence / anatomy / classical` | `collection` + `posture_group` (`standing`, `seated`, `kneeling`, `supine`, `prone`, `arm_support`) | The folder layout already provides this split, and it is a very useful filter |

### 4.3 Identity and idempotency

- `chunk_id = uuid5(NAMESPACE, f"{source_id}|{file_path}|{section_path}|{content_sha256}")`. Same content → same ID, so re-ingestion upserts instead of conflicting.
- `assets` are deduplicated by `sha256`; the same crop is never written to disk twice.
- `documents` are unique on `(source_id, file_path, content_sha256, pipeline_version)`. When the chunker changes, `pipeline_version` is bumped and old rows become `superseded`.

### 4.4 Postgres settings for this machine (`postgresql.conf`)

```
shared_buffers = 512MB
effective_cache_size = 2GB
work_mem = 16MB
maintenance_work_mem = 256MB     # for HNSW builds; can be raised temporarily during a build
max_connections = 30
```

A few thousand chunks × 1024 dimensions ≈ 10–20 MB of vectors plus the HNSW index. Memory is not a concern.

---

## 5. Configuration (`src/config.py`)

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_prefix="YOGA_")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str                    # postgresql+asyncpg://user:pass@localhost:5432/yoga
    db_pool_size: int = 5
    db_echo: bool = False

    data_dir: Path
    storage_dir: Path
    figure_dpi: int = 300

    admin_token: SecretStr               # Phase 1: simple token; real auth later

    # Embedding — disabled until Phase 5
    embedding_enabled: bool = False
    embedding_model: str = "BAAI/bge-m3"
    embedding_model_tag: str = "bge-m3@v1"   # value stored in chunk_embeddings.model
    embedding_dim: int = 1024
    embedding_batch_size: int = 8            # small, for 7.6 GB RAM
```

`get_settings()` returns a single instance via `lru_cache`; tests override it via environment variables or `app.dependency_overrides`.

---

## 6. API surface (v1)

All endpoints live under `/api/v1`.

| Method | Path | Description | Access |
|---|---|---|---|
| GET | `/health` | Is the app up | public |
| GET | `/health/ready` | DB connection, required extensions, migration revision | public |
| GET | `/documents` | Ingested documents with chunk/figure counts | admin |
| GET | `/documents/{id}` | Document details | admin |
| GET | `/chunks` | Filtered list: `posture_group`, `asana`, `section`, `safety_critical`, pagination | admin |
| GET | `/chunks/{id}` | Chunk + linked figures (metadata) | admin |
| GET | `/assets/{id}` | Figure metadata (labels, page, bbox) | admin |
| GET | `/assets/{id}/file` | PNG file (`FileResponse`) | **admin** — `user_visible=false` source figures never reach end users |
| POST | `/search` | `{query, filters, top_k, mode}`. Phase 3: `mode="lexical"` (FTS). With embeddings: `semantic` and `hybrid` | admin (for now) |

**Error contract:** every error is returned as `{"error": {"code": "...", "message": "..."}}`. Domain errors (`NotFoundError`, `ConflictError`) are mapped to HTTP codes in `core/errors.py`.

### 6.1 Request flow example: `POST /search` (lexical)

```mermaid
sequenceDiagram
    participant C as Client
    participant R as routers/search.py
    participant S as SearchService
    participant RP as ChunkRepository
    participant PG as PostgreSQL

    C->>R: POST /api/v1/search {query, filters, mode:"lexical"}
    R->>R: validate SearchRequest DTO
    R->>S: search(req, session)
    S->>RP: fts_search(query, filters, top_k)
    RP->>PG: websearch_to_tsquery + ts_rank_cd + WHERE filters
    PG-->>RP: rows
    RP-->>S: list of ChunkHit
    S->>RP: linked asset ids (chunk_assets)
    S-->>R: SearchResult
    R-->>C: 200 {hits:[{chunk_id, asana, section, snippet, score, asset_ids}]}
```

---

## 7. Slot reserved for the embedding service (next step)

**No code in this phase**; only the contract and the places it plugs into.

### 7.1 Interface

```python
class EmbeddingProvider(Protocol):
    model_tag: str          # "bge-m3@v1"
    dim: int                # 1024

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...
```

- Synchronous interface, because the model is CPU-bound. The API calls it via `run_in_threadpool` so the event loop is not blocked.
- `registry.get_provider(settings)` loads the model **once**, inside `lifespan`, when `embedding_enabled=True`.

### 7.2 Two usage paths

| Path | Where | What it does |
|---|---|---|
| Document embedding (bulk) | CLI: `python -m src.embeddings.cli backfill --model bge-m3@v1` | Embeds chunks without a row in `chunk_embeddings` in batches of 8 and writes them. Resumable |
| Query embedding (single) | API: `SearchService` | Embeds the query for `mode="semantic" / "hybrid"`, searches with pgvector `<=>`, merges with FTS via RRF in hybrid mode |

### 7.3 Memory budget on this machine (watch out)

| Component | Approx. RAM |
|---|---|
| bge-m3, fp32 (568M parameters) | ~2.3 GB |
| bge-m3, ONNX int8 | ~0.6–0.8 GB |
| FastAPI + SQLAlchemy | ~150 MB |
| Postgres (settings above) | ~0.6–1 GB |

With ~2.8 GB currently free, fp32 bge-m3 is **borderline**. Options (decided in the embedding phase with the `eval/text_embedding.py` benchmark):
1. ONNX/int8 quantized model. Recall loss must be measured.
2. A smaller model (e.g. Qwen3-Embedding-0.6B fp16).
3. Running embedding as a separate process (same interface, over HTTP). This isolates it but does not reduce total RAM on a single machine.

**Hard rule:** uvicorn `--workers 1`. Two workers means two model copies.

---

## 8. Dependencies

Installed in Phase 0 (`requirements.txt`):

```
uvicorn[standard]
sqlalchemy[asyncio]   # greenlet is required for async
asyncpg
alembic
pgvector              # SQLAlchemy Vector type
pytest
pytest-asyncio
httpx                 # async FastAPI test client
```

Added in Phase 1: `pdfplumber` (words, colours, vector objects; MIT) and `pypdfium2` pinned explicitly (rendering; Apache-2.0/BSD).

System: `sudo pacman -S pgvector`, then `CREATE EXTENSION vector;` (in the Phase 5 migration).

---

## 9. Implementation order

See `plan.md` for the detailed, phase-by-phase plan with exit criteria.

---

## 10. Open questions

| # | Question | Default recommendation |
|---|---|---|
| A1 | Images on disk or in BYTEA? | Disk + `storage_path` (implemented) |
| A2 | Keep `src/` or move to a `src/yoga_instructor/` package? | Keep `src/`; move when packaging is needed (implemented) |
| A3 | Docker or native Postgres? | Native for now (Docker daemon off, limited RAM) (implemented) |
| A4 | Auth in Phase 1? | Simple `X-Admin-Token` header; user auth in the agent phase (implemented) |
| A5 | `posture_group` enum or free text? | Enum (6 values, from folders) (implemented) |
