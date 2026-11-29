# Sözlük

| Terim | Anlamı | İlk geçtiği yer |
|---|---|---|
| Alembic | SQLAlchemy için migration aracı; uygulanan sürümü `alembic_version` tablosunda tutar | Bölüm 0 |
| App factory (uygulama fabrikası) | FastAPI uygulamasını kuran fonksiyon (`create_app()`); testler kendi uygulamalarını kurabilir | Bölüm 0 |
| Atomik yeniden adlandırma | Önce geçici dosyaya yazıp sonra `rename` etmek; okuyan ya eski dosyayı ya da yenisinin tamamını görür, asla yarımını | Bölüm 1 |
| bbox | Sınırlayıcı kutu `(x0, top, x1, bottom)`; burada PDF noktası cinsinden, orijin sol üstte | Bölüm 1 |
| Content addressing (içerik adresleme) | Saklanan veriyi byte'larının hash'iyle adlandırmak; aynı içerik → aynı yol | Bölüm 1 |
| `expire_on_commit` | SQLAlchemy ayarı; `False` iken commit sonrası yüklenmiş değerler korunur (async oturumlarda gerekli) | Bölüm 0 |
| Framed figure (çerçeveli figür) | Teal (bazen mavi) bir dikdörtgenin içindeki figür; içindeki her şey ona aittir | Bölüm 1 |
| Free figure (serbest figür) | Çerçevesiz figür; bölgesi resim + çizgiler + etiketlerden yeniden kurulur | Bölüm 1 |
| FTS | Tam metin arama (full-text search); Postgres `tsvector` + `tsquery`, GIN ile indekslenir | Bölüm 0 |
| Furniture (sayfa süsü) | İçerik olmayan sayfa öğeleri: sayfa üst başlıkları, sayfa numaraları | Bölüm 1 |
| Generated column (üretilmiş sütun) | Postgres'in her yazımda diğer sütunlardan hesapladığı sütun (bizdeki `chunks.fts`) | Bölüm 0 |
| GIN index | Diziler, JSONB ve `tsvector` üzerinde "içeriyor mu" sorguları için Postgres indeks türü | Bölüm 0 |
| Idempotent | Bir işlemi iki kez çalıştırmak bir kez çalıştırmakla aynı etkiyi yapar (yeniden ingestion idempotent olmalı) | Bölüm 0 |
| Leader line (bağlantı çizgisi) | Bir etiketi çizimde adını verdiği yere bağlayan ince çizgi | Bölüm 1 |
| Lifespan | Açılışta ve kapanışta bir kez çalışan FastAPI kancası | Bölüm 0 |
| Naming convention (isimlendirme kuralı) | Constraint/indeks isimleri için şablon; migration'lar onlara güvenilir şekilde başvurabilir | Bölüm 0 |
| PDF noktası (point) | 1/72 inç; buradaki sayfalar 504 × 720 pt | Bölüm 1 |
| Raster / vektör | Pikseller (sabit çözünürlük) ve çizim talimatları (her çözünürlük) | Bölüm 1 |
| Readiness check (hazırlık kontrolü) | `/health/ready`: uygulama iş yapabilir mi (DB, eklentiler, migration'lar)? Değilse 503 | Bölüm 0 |
| `SecretStr` | Değerini loglarda ve `repr()` çıktısında gizleyen pydantic tipi | Bölüm 0 |
| Timing attack (zamanlama saldırısı) | Bir karşılaştırmanın ne kadar sürdüğünden sırrı tahmin etmek; `secrets.compare_digest` ile önlenir | Bölüm 0 |
| uuid5 | Bir namespace + isimden türetilen deterministik UUID; aynı girdi → aynı id | Bölüm 0 |
