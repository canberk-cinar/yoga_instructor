# Backend Uygulama Planı — Faz Faz

> **Tarih:** 2026-11-30 · **İlgili dokümanlar:** `ARCHITECTURE.md` (yapı), `../plan.md` (genel tasarım: agent, guardrail, KVKK)
> **Kural:** Bir faz, "Bitti kriterleri"nin hepsi sağlanmadan kapanmaz. Her faz sonunda testler yeşil, `alembic check` temiz olmalı ve bir commit atılmalı.

## Genel bakış

| Faz | Konu | Çıktı | Tahmini süre | Durum |
|---|---|---|---|---|
| 0 | İskelet | Çalışan FastAPI + Postgres + Alembic + test altyapısı | — | ✅ Tamam |
| 1 | Ingestion I: parse + figürler (dry-run) | JSON + etiketli figür PNG'leri, DB'ye yazmadan | 3–4 gün | ⏳ Sıradaki |
| 2 | Ingestion II: chunking + DB yazımı | 72 PDF → `chunks`, `assets`, `chunk_assets` | 3–4 gün | |
| 3 | Okuma API'si + lexical arama | `/documents`, `/chunks`, `/assets`, `/search` (FTS) | 2–3 gün | |
| 4 | Altın set v0 + lexical baseline | Ölçülebilir retrieval (Recall@k, MRR) | 2–3 gün | |
| 5 | **Embedding servisi** | pgvector, model seçimi, backfill, semantic arama | 4–5 gün | |
| 6 | Hibrit arama + reranker | RRF + bge-reranker, ölçülmüş iyileşme | 3–4 gün | |
| 7 | Glossary + Türkçe sorgu köprüsü | TR sorgu → EN korpus | 3–4 gün | |
| → | `../plan.md` Faz 3+ | Agent (LangGraph), guardrail, güvenlik | — | |

Fazlar sıralıdır. Tek istisna: Faz 4'ün altın set **etiketleme** işi Faz 2 bittiğinde paralel başlayabilir.

---

## Faz 0 — İskelet ✅

**Yapılanlar**
- [x] Klasör yapısı (`ARCHITECTURE.md §3`)
- [x] `src/config.py`: `YOGA_` önekli ayarlar, `.env` / `.env.example`
- [x] `src/database/`: async engine, oturum yönetimi, naming convention
- [x] ORM modelleri: `sources`, `documents`, `chunks` (FTS generated column + GIN), `assets` (etiketler + GIN, `source_figure` görünmezlik constraint'i), `chunk_assets`
- [x] Alembic (async), ilk migration; upgrade → downgrade → upgrade denendi
- [x] `src/core/`: loglama, hata sözleşmesi (`{"error": {...}}`), lifespan
- [x] `/api/v1/health`, `/api/v1/health/ready` (DB, eklentiler, migration revizyonu)
- [x] `X-Admin-Token` bağımlılığı (`require_admin`)
- [x] Test altyapısı: `yoga_test` DB'si her oturumda sıfırdan migrate edilir; 7 test
- [x] `.gitignore`: `backend/data/`, `backend/out/`, `backend/storage/`, `.env`

**Senin yapman gereken (Faz 5'ten önce, şimdi de olur)**
- [ ] `sudo pacman -S pgvector`

**Komutlar**
```bash
cd backend
.venv/bin/alembic upgrade head
.venv/bin/python -m pytest -q
.venv/bin/uvicorn main:app --workers 1 --reload
```

---

## Faz 1 — Ingestion I: parse + figürler (dry-run)

**Amaç:** Her PDF'ten temiz metin blokları, etiketli figür kırpımları ve kas etiketleri çıkarmak. Bu fazda **DB'ye yazma yok**.

**Görevler**
- [ ] `requirements.txt`'e `pdfplumber` ekle
- [ ] `ingestion/manifest.py`: klasör → `posture_group` eşlemesi; dosya adından kitap sayfası (`046_...` → 46); kaynak bilgisi (`source_id`, lisans, atıf)
- [ ] `ingestion/parse.py`: sayfa başına kelimeler + font boyutu/kalınlığı + bbox (pdfplumber), raster resim bbox'ları, çizgiler
- [ ] `ingestion/figures.py`
  - [ ] Figür bölgesi = resim bbox ∪ resmin üstündeki/yanındaki etiket kelimeleri ∪ bağlantı çizgileri
  - [ ] Etiket kelimelerini satırlara birleştir → `labels[]` (ör. `"Tensor fascia lata"` iki satırdan tek etiket)
  - [ ] Bölgeyi pypdfium2 ile 300 DPI render → `storage/assets/<sha[:2]>/<sha>.png`
  - [ ] Etiket kelimelerini gövde metninden **çıkar** (chunk'ları kirletmesin)
  - [ ] Çerçeveli bilgi figürleri (ör. Tadasana ayak figürü): caption'ı ayrı tut
- [ ] `ingestion/cli.py`: `python -m src.ingestion.cli parse <yol> --dry-run --out out/dry_run/`
- [ ] Rapor: dosya başına sayfa, figür, etiket sayısı; etiketsiz figürler; boş sayfalar

**Önce iki dosyada, sonra tüm korpusta:** `046_Vrksasana_Tree_Pose.pdf`, `034_Tadasana_Mountain_Pose.pdf`

**Testler**
- [ ] Birim: etiket birleştirme, bbox birleşimi, dosya adı → sayfa ayrıştırma
- [ ] Entegrasyon: telifsiz, elle üretilmiş tek sayfalık bir fixture PDF (resim + üstüne metin etiketi)

**Bitti kriterleri**
- [ ] Vrksasana ana figüründe (s. 46) 13 kas etiketinin tamamı `labels[]`'ta, gövde metninde hiçbiri yok
- [ ] 72 dosyanın tamamı hatasız işleniyor; toplam süre ve en yüksek RAM raporda
- [ ] Rastgele 10 figür kırpımı gözle kontrol edildi (etiket kesilmemiş, komşu metin girmemiş)

---

## Faz 2 — Ingestion II: chunking + DB yazımı

**Amaç:** Faz 1 çıktısını yapılandırılmış chunk'lara çevirip idempotent biçimde DB'ye yazmak.

**Görevler**
- [ ] `ingestion/chunkers/pose.py`: başlık tabanlı ayrıştırıcı
  - [ ] Başlık bloğu: Sanskrit adı, İngilizce adı, telaffuz, etimoloji → poz metadata'sı (chunk değil)
  - [ ] Bölümler: `Classification and Level`, `Key Structures`, `Joint Actions`, `Working`, `Lengthening`, `Notes`, `Breathing`, `Cautions` → her biri bir chunk
  - [ ] `"<Poz> Variation"` başlıkları → `variation` alanı, bölümler yeniden başlar
  - [ ] `(continued)` ve sayfa numaralarını temizle; sayfa sınırını aşan bölümleri birleştir
  - [ ] `Cautions` → `safety_critical=true`
  - [ ] `content_for_embedding` = `"{asana_sanskrit} ({asana_en}) — {variation} — {section}: {content}"`
- [ ] `ingestion/chunkers/prose.py`: giriş ve bölüm girişleri için başlık + paragraf chunking (hedef 300–500 token, %10–15 örtüşme)
- [ ] Figür ↔ chunk bağlantısı: aynı poz/varyasyondaki chunk'lara `illustrates`; caption'lı figürler için `caption_of`
- [ ] `ingestion/writer.py`: tek transaction'da upsert; `chunk_id` = uuid5; `documents` sha256 ile tekrar kontrolü; pipeline sürümü değişince eski kayıtlar `superseded`
- [ ] CLI: `ingest <yol> [--dry-run]`; `sources` kaydını oluşturan `seed-source` komutu
- [ ] Ingestion raporu: chunk sayısı, bölüm dağılımı, token histogramı, `safety_critical` sayısı, bağlantısız figürler

**Testler**
- [ ] Birim: bölüm ayrıştırıcı (fixture metinle), uuid5 kararlılığı
- [ ] Entegrasyon: aynı dosyayı iki kez ingest et → satır sayıları değişmiyor (idempotent)

**Bitti kriterleri**
- [ ] 65 poz dosyasının her birinde en az `Classification`, `Working` ve (varsa) `Cautions` chunk'ı var
- [ ] Bağlantısız (hiçbir chunk'a bağlı olmayan) figür sayısı raporda ve gerekçeli
- [ ] Yeniden ingestion idempotent
- [ ] `psql` ile kontrol: `SELECT section, count(*) FROM chunks GROUP BY 1` mantıklı dağılım veriyor

---

## Faz 3 — Okuma API'si + lexical arama

**Amaç:** Ingest edilen veriyi API üzerinden incelenebilir ve aranabilir yapmak.

**Görevler**
- [ ] `repositories/`: `document_repo`, `chunk_repo` (filtreli liste, sayfalama), `asset_repo`
- [ ] `services/`: `chunk_service`, `asset_service`, `search_service` (şimdilik sadece `lexical`)
- [ ] `api/schemas/`: DTO'lar (ORM nesnesi dışarı sızmaz)
- [ ] Router'lar (`ARCHITECTURE.md §6`): `/documents`, `/chunks`, `/assets/{id}`, `/assets/{id}/file`, `POST /search`
- [ ] FTS sorgusu: `websearch_to_tsquery('english', …)` + `ts_rank_cd`, filtreler: `posture_group`, `asana`, `section`, `safety_critical`
- [ ] `/assets/{id}/file`: path traversal koruması (yol mutlaka `storage_dir` altında olmalı)

**Testler**
- [ ] API: her endpoint için mutlu yol + 401 (token yok) + 404
- [ ] Arama: `"psoas"` → Vrksasana chunk'ı ilk 5'te

**Bitti kriterleri**
- [ ] `/docs` (Swagger) üzerinden tüm endpoint'ler elle denendi
- [ ] Testler yeşil

---

## Faz 4 — Altın set v0 + lexical baseline

**Amaç:** Embedding'e geçmeden önce ölçüm altyapısını kurmak. Embedding'in getirdiği iyileşme sayıyla görülebilsin.

**Görevler**
- [ ] `eval/datasets/gold_v0.jsonl`: 60–100 soru, her biri için doğru `chunk_id`'ler
  - [ ] Karışım: %40 Türkçe, %60 İngilizce; poz adı, kas adı, güvenlik (`Cautions`), nefes, anatomi soruları
  - [ ] Örnekler: "Ağaç duruşunda hangi kaslar çalışır?", "Which poses should people with vertigo be careful with?"
- [ ] `eval/runners/retrieval_eval.py`: Recall@5, Recall@10, MRR; mod ve filtre parametreli
- [ ] Rapor dosyası: `eval/reports/<tarih>_<mod>.json`

**Bitti kriterleri**
- [ ] Lexical baseline sayıları kayıtlı (TR soruların düşük çıkması beklenir: Faz 7'nin gerekçesi)

---

## Faz 5 — Embedding servisi

**Amaç:** Chunk'ları vektörleştirip semantic arama eklemek. Bu makinenin RAM sınırı (~2.8 GB boş) içinde kalarak.

**Ön koşul:** `pgvector` kurulu (`sudo pacman -S pgvector`), `/health/ready` → `"vector": true`

**Görevler**
- [ ] **Model benchmark'ı** (`src/eval/text_embedding.py` genişletilir), altın sette ve RAM ölçümüyle:

  | Aday | Boyut | Not |
  |---|---|---|
  | bge-m3 fp32 | 1024 | Referans; ~2.3 GB RAM, sınırda |
  | bge-m3 ONNX int8 | 1024 | ~0.7 GB; recall kaybı ölçülecek |
  | Qwen3-Embedding-0.6B | 1024 | Alternatif |
  | multilingual-e5-large-instruct | 1024 | Alternatif |

  Karar kriteri: TR sorularda Recall@10, ardından RAM, ardından sorgu gecikmesi. Karar `docs/adr/` altına yazılır.
- [ ] `embeddings/base.py`: `EmbeddingProvider` Protocol (`ARCHITECTURE.md §7.1`)
- [ ] `embeddings/<seçilen>.py` + `registry.py`; model `lifespan` içinde `embedding_enabled=true` ise bir kez yüklenir
- [ ] Migration 0002: `CREATE EXTENSION vector`, `chunk_embeddings` tablosu, `model` + `posture_group` sütunları, HNSW index (`m=16, ef_construction=64`, cosine)
- [ ] `embeddings/cli.py backfill --model <tag>`: eksik embedding'leri 8'li batch'lerle yazar, kaldığı yerden devam eder, ilerleme çıktısı verir
- [ ] `search_service`: `mode="semantic"`; sorgu embedding'i `run_in_threadpool` ile; `/health/ready` artık `vector`'ü zorunlu sayar
- [ ] Altın sette semantic sonuçları ölç

**Bitti kriterleri**
- [ ] Tüm aktif chunk'ların embedding'i var (`count` eşit)
- [ ] Semantic arama Recall@10'da lexical'dan iyi (özellikle TR sorularda)
- [ ] API + model + Postgres birlikte çalışırken sistem swap'a düşmüyor (`free -h` ile kontrol)
- [ ] Sorgu gecikmesi p95 < 500 ms (CPU)

---

## Faz 6 — Hibrit arama + reranker

**Görevler**
- [ ] `mode="hybrid"`: lexical ve semantic ilk 50'şer → RRF (k=60) → dedupe
- [ ] `bge-reranker-v2-m3` (ya da daha hafif bir alternatif) ilk 20'yi yeniden sıralar; RAM bütçesi Faz 5'teki gibi ölçülür
- [ ] Parent-child: eşleşen chunk'la birlikte aynı pozun başlık metadata'sı döner
- [ ] Eval: lexical / semantic / hybrid / hybrid+rerank karşılaştırma tablosu

**Bitti kriterleri**
- [ ] Hybrid+rerank, semantic'ten ölçülebilir şekilde iyi; değilse reranker devre dışı kalır ve bu karar kaydedilir

---

## Faz 7 — Glossary + Türkçe sorgu köprüsü

**Görevler**
- [ ] `glossary`, `glossary_aliases` tabloları (`../plan.md §4.2`); 65 poz için Sanskrit / IAST / EN / TR adları
- [ ] Kas adları sözlüğü: `assets.labels`'tan toplanan liste + TR karşılıkları
- [ ] Sorgu ön işleme: TR poz/kas adlarını glossary'den tespit et → filtre ve sorguya EN/Sanskrit terimi ekle
- [ ] `chunks.asana_sanskrit` → `asana_name[]` (glossary FK) migration'ı
- [ ] Eval: TR sorularda Faz 6'ya göre iyileşme

**Bitti kriterleri**
- [ ] "Ağaç duruşu" ve "Vrksasana" sorguları aynı chunk'ları getiriyor
- [ ] TR soruların Recall@10'u EN sorulara yakın

---

## Sonrası: `../plan.md` ile birleşme

Bu fazlar bittiğinde retrieval katmanı hazırdır. Sonraki adımlar tasarım dokümanındaki sırayla gelir: LLM soyutlama katmanı → LangGraph akışı → kontrendikasyon motoru ve guardrail'ler (`Cautions` chunk'ları burada kural tablosunun ham kaynağı olur) → illüstrasyon katmanı (`assets.labels` → `highlight_muscles[]`).

## Açık kararlar

| # | Karar | Ne zaman gerekli |
|---|---|---|
| K1 | `sources` kaydı: kitabın adı, lisansı, atıf metni | Faz 2 başı |
| K2 | Embedding modeli | Faz 5 benchmark'ı sonrası |
| K3 | Reranker kalsın mı | Faz 6 sonu |
| K4 | Altın seti kim etiketliyor, kaç soru | Faz 4 başı |
