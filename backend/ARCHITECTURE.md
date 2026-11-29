# Backend Mimarisi — FastAPI + PostgreSQL (pgvector)

> **Durum:** v1 — iskelet kuruldu (bkz. `plan.md` Faz 0) · **Tarih:** 2026-11-30 · **Kapsam:** API iskeleti, veritabanı katmanı, ingestion'ın backend'e bağlanması, embedding servisi için ayrılmış yer.
> `../plan.md` (tasarım dokümanı) ile ilişkisi: Buradaki tablolar `../plan.md §4.2` şemasının **Faz 0–1 alt kümesidir**. Glossary, güvenlik kuralları, çeviri, bellek ve agent (LangGraph) bu dokümanın kapsamı dışındadır, sonra aynı iskelete eklenir.

---

## 1. Kısıtlar (tasarımı belirleyen gerçekler)

| Kısıt | Değer | Tasarıma etkisi |
|---|---|---|
| CPU | i5-8265U, 4 çekirdek / 8 thread | Ağır işler (ingestion, embedding) API sürecinin dışında ya da threadpool'da |
| RAM | 7.6 GB, çalışma anında ~2.8 GB boş | **Tek uvicorn worker** (her worker modeli ayrı yükler). Postgres ayarları küçük tutulur |
| GPU | MX250, 2 GB | Kullanılmıyor, her şey CPU |
| Postgres | Yerel kurulum, 18.7, çalışıyor | Docker kapalı, **native Postgres** kullanılır. DB'ler: `yoga`, `yoga_test` (sahip: `yoga`). `pgvector` **kurulu değil** (`sudo pacman -S pgvector`) → `chunk_embeddings` Faz 5'teki ayrı migration'la gelir |
| Korpus | 72 PDF, 204 sayfa, ~260 figür | Tek düğüm yeterli, tüm veri birkaç yüz MB'ı geçmez |

---

## 2. Katmanlı mimari

```mermaid
flowchart TB
    subgraph Client["İstemci"]
        C["Web UI / curl / test"]
    end

    subgraph API["FastAPI süreci (uvicorn, 1 worker)"]
        R["api/routers<br/>HTTP, doğrulama, DTO"]
        S["services<br/>iş mantığı"]
        RP["repositories<br/>SQL sorguları"]
        EP["embeddings<br/>EmbeddingProvider (sonra)"]
    end

    subgraph CLI["CLI süreçleri (API'den bağımsız)"]
        ING["ingestion<br/>PDF → chunk + figür"]
        EMB["embed backfill (sonra)"]
    end

    subgraph Storage["Depolama"]
        PG[("PostgreSQL 18<br/>+ pgvector, pg_trgm, unaccent")]
        FS[("storage/assets/<br/>figür PNG'leri")]
    end

    C --> R --> S --> RP --> PG
    S -. sorgu embedding .-> EP
    ING --> PG
    ING --> FS
    EMB --> EP
    EMB --> PG
    R -. dosya servisi (admin) .-> FS
```

**Katman kuralları:**

| Katman | Sorumluluk | Yapmaz |
|---|---|---|
| `api/routers` | Endpoint, Pydantic DTO, auth bağımlılıkları, HTTP hata kodları | SQL yazmaz, ORM nesnesi döndürmez |
| `services` | İş akışı, birden fazla repository'yi birleştirme, transaction sınırı | HTTP bilmez (`Request`, `HTTPException` yok) |
| `repositories` | Tek tabloya/agregaya ait sorgular (ORM + ham SQL) | İş kuralı içermez |
| `database/models` | SQLAlchemy ORM tanımları | Mantık içermez |
| `ingestion`, `embeddings` | Ağır, CPU'ya bağlı işler | API isteği içinde senkron çalışmaz |

**Neden ingestion HTTP değil CLI:** 204 sayfalık Docling çalıştırması dakikalar sürer ve RAM ister. API sürecinde yapılırsa tek worker'ı bloke eder. Tek seferlik, tekrarlanabilir bir komut (`--dry-run` destekli) daha güvenlidir. İleride gerekirse `POST /admin/ingest` sadece arka planda bir işi tetikleyen ince bir sarmalayıcı olur.

---

## 3. Klasör yapısı

Mevcut `backend/src/` düzeni korunur (`../plan.md §11`'deki `src/yoga_instructor/` paket adı yerine). Yeni olanlar `+` ile işaretli.

```
backend/
├── main.py                      # uvicorn giriş noktası: from src.app import create_app
├── requirements.txt
├── .env / .env.example        + # .env git'e girmez
├── alembic.ini                + 
├── migrations/                + # Alembic (async env.py)
│   └── versions/
├── data/                        # kaynak PDF'ler — GIT'E GİRMEMELİ (telif)
├── out/                         # Docling ara çıktıları — git'e girmemeli
├── storage/                   + # üretilen dosyalar — git'e girmez
│   └── assets/<sha256[:2]>/<sha256>.png
├── src/
│   ├── app.py                 + # create_app(): router kaydı, lifespan, middleware
│   ├── config.py                # Settings (pydantic-settings)
│   ├── core/                  +
│   │   ├── logging.py
│   │   ├── errors.py            # domain hataları → HTTP eşlemesi
│   │   └── lifespan.py          # DB engine aç/kapat, (sonra) embedding modeli yükle
│   ├── database/
│   │   ├── base.py            + # DeclarativeBase + naming convention
│   │   ├── session.py         + # async engine, async_sessionmaker, get_session()
│   │   └── models/
│   │       ├── source.py      +
│   │       ├── document.py    +
│   │       ├── chunk.py       +
│   │       ├── asset.py       + # assets + chunk_assets
│   │       ├── enums.py         # collection, posture_group, doc_status, asset_kind
│       └── (embedding.py)   # chunk_embeddings — Faz 5'te, pgvector kurulunca
│   ├── repositories/          +
│   │   ├── chunk_repo.py
│   │   ├── document_repo.py
│   │   └── asset_repo.py
│   ├── services/              +
│   │   ├── chunk_service.py
│   │   ├── asset_service.py
│   │   └── search_service.py    # şimdi: FTS. Sonra: vektör + hibrit (RRF)
│   ├── api/                   +
│   │   ├── deps.py              # get_session, get_settings, require_admin
│   │   ├── schemas/             # Pydantic DTO'lar (ORM'den ayrı)
│   │   └── routers/
│   │       ├── health.py
│   │       ├── documents.py
│   │       ├── chunks.py
│   │       ├── assets.py
│   │       └── search.py
│   ├── ingestion/             +
│   │   ├── cli.py               # python -m src.ingestion.cli ingest data/ --dry-run
│   │   ├── parse.py             # Docling + pdfplumber (kelime/çizgi bbox)
│   │   ├── figures.py           # figür bölgesi + pypdfium2 300 DPI kırpım + etiketler
│   │   ├── chunkers/
│   │   │   ├── pose.py          # poz sayfaları: başlık tabanlı bölüm chunk'ları
│   │   │   └── prose.py         # giriş / bölüm girişleri
│   │   ├── manifest.py          # klasör → collection, kaynak bilgisi
│   │   └── writer.py            # idempotent DB yazımı (upsert, sha256)
│   ├── embeddings/            + # ŞİMDİLİK SADECE ARAYÜZ (§7)
│   │   ├── base.py              # EmbeddingProvider Protocol
│   │   └── registry.py
│   └── eval/                    # mevcut (text_embedding.py, image_embedding.py)
└── tests/                     +
    ├── unit/
    └── integration/             # gerçek Postgres'e karşı (ayrı test DB'si)
```

---

## 4. Veritabanı katmanı

### 4.1 Teknik seçimler

| Konu | Seçim | Gerekçe |
|---|---|---|
| Sürücü | **SQLAlchemy 2.x async + asyncpg** | FastAPI async ile doğal; asyncpg en hızlı Postgres sürücüsü |
| Oturum | İstek başına `AsyncSession` (`Depends(get_session)`), `expire_on_commit=False` | Transaction sınırı service katmanında |
| Migration | **Alembic** (async `env.py`, autogenerate + elle gözden geçirme) | Şema değişikliği izlenebilir; pgvector/FTS/partial index'ler elle yazılır |
| Vektör tipi | `pgvector` Python paketi (`Vector(1024)`) | ORM'de doğrudan sütun tipi |
| Bağlantı havuzu | `pool_size=5, max_overflow=5` | Tek worker için fazlası gereksiz |
| Ham SQL | Hibrit arama gibi karmaşık sorgular `text()` ile repository içinde | ORM'le ifade etmek zor ve okunaksız |

### 4.2 Faz 1 tabloları (plan §4.2'nin alt kümesi)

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
        uuid chunk_id PK "deterministik"
        uuid document_id FK
        uuid parent_chunk_id FK
        text collection "1_Ayakta → standing"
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

**../plan.md'den bilinçli sapmalar (karar senin):**

| Konu | ../plan.md | Bu taslak | Neden |
|---|---|---|---|
| Görsel saklama | `assets.content BYTEA` | Diskte dosya + DB'de `storage_path` ve `sha256` | DB yedeği hafif kalır. Dosya servisi ve önizleme kolaylaşır. Ölçek küçük olduğu için BYTEA da çalışır, bu bir tercih |
| Figür etiketleri | Yok | `assets.labels TEXT[]` (GIN index) | PDF'teki vektör kas etiketleri kesin veri. Glossary/kas eşlemesine doğrudan girdi olur |
| Poz alanları | `asana_name TEXT[]` (glossary FK) | Faz 1'de düz `asana_sanskrit`, `asana_en` | Glossary tablosu henüz yok. Glossary gelince `asana_name[]`'e taşınır |
| Collection | `practice / health_evidence / anatomy / classical` | Bu korpus tek kaynak olduğu için `collection` + `posture_group` (`standing`, `seated`, `kneeling`, `supine`, `prone`, `arm_support`) | Klasör yapın zaten bu ayrımı veriyor; filtre olarak çok değerli |

### 4.3 Kimlik ve idempotentlik

- `chunk_id = uuid5(NAMESPACE, f"{source_id}|{file_path}|{section_path}|{content_sha256}")`. Aynı içerik → aynı ID. Yeniden ingestion çakışma yerine upsert yapar.
- `assets` `sha256` ile tekilleştirilir. Aynı kırpım ikinci kez diske yazılmaz.
- `documents` `(source_id, content_sha256, pipeline_version)` benzersizdir. Chunker değişince `pipeline_version` artar, eski kayıtlar `superseded` olur.

### 4.4 Bu makine için Postgres ayarları (`postgresql.conf`)

```
shared_buffers = 512MB
effective_cache_size = 2GB
work_mem = 16MB
maintenance_work_mem = 256MB     # HNSW build için; build sırasında geçici artırılabilir
max_connections = 30
```

Birkaç bin chunk × 1024 boyut ≈ 10–20 MB vektör + HNSW indeksi. Bellek sorunu değil.

---

## 5. Yapılandırma (`src/config.py`)

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="YOGA_")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: PostgresDsn            # postgresql+asyncpg://user:pass@localhost:5432/yoga
    db_pool_size: int = 5
    db_echo: bool = False

    data_dir: Path = Path("data")
    storage_dir: Path = Path("storage")
    figure_dpi: int = 300

    admin_token: SecretStr               # Faz 1: basit token; sonra gerçek auth

    # Embedding — Faz 1'de kapalı
    embedding_enabled: bool = False
    embedding_model: str = "BAAI/bge-m3"
    embedding_model_tag: str = "bge-m3@v1"   # chunk_embeddings.model değeri
    embedding_dim: int = 1024
    embedding_batch_size: int = 8            # 7.6 GB RAM için küçük
```

`get_settings()` `lru_cache` ile tek örnek döner, testlerde `app.dependency_overrides` ile değiştirilir.

---

## 6. API yüzeyi (v1)

Tüm endpoint'ler `/api/v1` altında.

| Metot | Yol | Açıklama | Erişim |
|---|---|---|---|
| GET | `/health` | Uygulama ayakta mı | açık |
| GET | `/health/ready` | DB bağlantısı + `vector` eklentisi var mı | açık |
| GET | `/documents` | Ingest edilmiş dokümanlar, chunk/figür sayıları | admin |
| GET | `/documents/{id}` | Doküman detayı | admin |
| GET | `/chunks` | Filtreli liste: `posture_group`, `asana`, `section`, `safety_critical`, sayfalama | admin |
| GET | `/chunks/{id}` | Chunk + bağlı figürler (metadata) | admin |
| GET | `/assets/{id}` | Figür metadata (etiketler, sayfa, bbox) | admin |
| GET | `/assets/{id}/file` | PNG dosyası (`FileResponse`) | **admin** — `user_visible=false` kaynak figürler son kullanıcıya gitmez |
| POST | `/search` | `{query, filters, top_k, mode}`. Faz 1: `mode="lexical"` (FTS). Embedding gelince `semantic` ve `hybrid` | admin (şimdilik) |

**Hata sözleşmesi:** tüm hatalar `{"error": {"code": "...", "message": "..."}}` biçiminde döner. Domain hataları (`NotFound`, `Conflict`) `core/errors.py`'de HTTP koduna eşlenir.

### 6.1 İstek akışı örneği: `POST /search` (lexical)

```mermaid
sequenceDiagram
    participant C as İstemci
    participant R as routers/search.py
    participant S as SearchService
    participant RP as ChunkRepository
    participant PG as PostgreSQL

    C->>R: POST /api/v1/search {query, filters, mode:"lexical"}
    R->>R: SearchRequest DTO doğrulama
    R->>S: search(req, session)
    S->>RP: fts_search(query, filters, top_k)
    RP->>PG: websearch_to_tsquery + ts_rank_cd + WHERE filtreleri
    PG-->>RP: satırlar
    RP-->>S: ChunkHit listesi
    S->>RP: bağlı asset id'leri (chunk_assets)
    S-->>R: SearchResult
    R-->>C: 200 {hits:[{chunk_id, asana, section, snippet, score, asset_ids}]}
```

---

## 7. Embedding servisi için ayrılan yer (sonraki adım)

Bu fazda **kod yazılmaz**, yalnızca sözleşme ve takılacağı yerler belirlenir.

### 7.1 Arayüz

```python
class EmbeddingProvider(Protocol):
    model_tag: str          # "bge-m3@v1"
    dim: int                # 1024

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...
```

- Senkron arayüz: model CPU'ya bağlı. API'de `run_in_threadpool` ile çağrılır, event loop bloke olmaz.
- `registry.get_provider(settings)` modeli **bir kez**, `lifespan` içinde ve `embedding_enabled=True` ise yükler.

### 7.2 İki kullanım yolu

| Yol | Nerede | Ne yapar |
|---|---|---|
| Doküman embedding (toplu) | CLI: `python -m src.embeddings.cli backfill --model bge-m3@v1` | `chunk_embeddings`'te karşılığı olmayan chunk'ları 8'li batch'lerle embed eder ve yazar. Kaldığı yerden devam eder |
| Sorgu embedding (tekil) | API: `SearchService` | `mode="semantic" / "hybrid"` için sorguyu embed eder, pgvector `<=>` ile arar, hibritte FTS ile RRF birleştirir |

### 7.3 Bu makinede bellek bütçesi (dikkat)

| Bileşen | Yaklaşık RAM |
|---|---|
| bge-m3, fp32 (568M parametre) | ~2.3 GB |
| bge-m3, ONNX int8 | ~0.6–0.8 GB |
| FastAPI + SQLAlchemy | ~150 MB |
| Postgres (yukarıdaki ayarlarla) | ~0.6–1 GB |

Şu anki ~2.8 GB boş RAM ile fp32 bge-m3 **sınırda**. Seçenekler (embedding fazında `eval/text_embedding.py` benchmark'ıyla karar verilir):
1. ONNX/int8 quantize model. Recall kaybı ölçülmeli.
2. Daha küçük model (ör. Qwen3-Embedding-0.6B fp16).
3. Embedding'i ayrı bir süreç olarak çalıştırma (API'yle aynı arayüz, HTTP üzerinden). Ancak tek makinede toplam RAM'i azaltmaz, sadece izole eder.

**Kesin kural:** uvicorn `--workers 1`. İki worker iki model kopyası demektir.

---

## 8. Bağımlılıklar

`requirements.txt`'e eklenecekler:

```
uvicorn[standard]
asyncpg
alembic
pgvector              # SQLAlchemy Vector tipi
pdfplumber            # kelime/çizgi bbox (MIT)
pypdfium2             # figür kırpım render (Docling ile zaten geliyor)
# test
pytest
pytest-asyncio
httpx                 # FastAPI test client (async)
```

Sistem: `sudo pacman -S pgvector`, sonra DB'de `CREATE EXTENSION vector;` (ilk Alembic migration'ında).

---

## 9. Uygulama sırası

1. **Altyapı:** `.gitignore`'a `backend/data/`, `backend/out/`, `backend/storage/` ekle. pgvector'u kur, `yoga` DB'sini ve kullanıcısını oluştur. `.env.example` yaz.
2. **İskelet:** `app.py`, `lifespan`, `session.py`, `/health` ve `/health/ready` çalışır hale gelir.
3. **Şema:** ORM modelleri + ilk Alembic migration (eklentiler, enum'lar, FTS generated column, GIN index'ler).
4. **Ingestion (dry-run):** Vrksasana + Tadasana → JSON + figür PNG'leri. Göz ile kontrol.
5. **Ingestion (yazma):** 72 PDF → DB + `storage/assets/`. Ingestion raporu (chunk sayısı, figür sayısı, etiket sayısı).
6. **Okuma API'si:** `/documents`, `/chunks`, `/assets`, `/search` (lexical).
7. **Testler:** repository'ler için entegrasyon testi (test DB'si), API için httpx testleri.
8. **→ Embedding fazı:** model benchmark'ı → provider → backfill CLI → HNSW index migration'ı → `semantic`/`hybrid` arama.

---

## 10. Açık sorular (senin kararın)

| # | Soru | Varsayılan önerim |
|---|---|---|
| A1 | Görseller diskte mi, BYTEA'da mı? | Disk + `storage_path` |
| A2 | `src/` mi kalsın, `src/yoga_instructor/` paketi mi? | Mevcut `src/` kalsın; paketleme gerekince taşınır |
| A3 | Docker'a geçilecek mi, native Postgres mi? | Şimdilik native (Docker daemon kapalı, RAM kısıtlı) |
| A4 | Faz 1'de auth? | Basit `X-Admin-Token` başlığı; kullanıcı auth'u agent fazında |
| A5 | `posture_group` enum mu, serbest metin mi? | Enum (6 değer, klasörlerden) |
