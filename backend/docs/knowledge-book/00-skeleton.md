# Faz 0 — İskelet

> Durum: tamam · Son güncelleme: 2026-11-30 · Plan: backend/plan.md#phase-0--skeleton-

## 1. Problem

Herhangi bir RAG mantığı yazmadan önce şunları yapabilen bir backend'e ihtiyacımız var: ayağa kalkmak,
Postgres ile konuşmak, şemasını kontrollü bir şekilde değiştirmek, kendi sağlık durumunu raporlamak ve
gerçek bir veritabanına karşı test edilebilmek. Bunları baştan yanlış kurmak pahalıdır, çünkü sonraki her
faz (ingestion, embedding, agent) bu parçaların üstüne oturur.

Seçimleri belirleyen kısıtlar (geliştirme makinesinde ölçüldü):

| Gerçek | Sonucu |
|---|---|
| 7.6 GB RAM, ~2.8 GB boş | tek uvicorn worker; küçük bağlantı havuzu |
| Yerel Postgres 18.7 çalışıyor, Docker daemon kapalı | docker-compose yok; yerel bir `yoga` rolü ve iki veritabanı |
| pgvector kurulu değil | vektör tablosu kendi migration'ına ertelendi (Faz 5) |

## 2. Temel kavramlar

- **Uygulama fabrikası (app factory)** — FastAPI uygulamasını kuran bir fonksiyon (`create_app()`). Testler
  global bir uygulamayı import etmek yerine, farklı ayarlarla taze bir uygulama kurabilir.
- **Lifespan** — açılışta bir kez ve kapanışta bir kez çalışan kod (DB engine'ini aç/kapat; ileride embedding
  modelini bir kez yükle).
- **Async session** — SQLAlchemy'nin tek bir istek için iş birimi. asyncio ile, oturum kapandıktan sonra
  "lazy loading" (ihtiyaç anında veritabanından yükleme) yapılamaz; aşağıdaki bazı ayarlar bundan doğar.
- **Migration** — şemayı değiştiren, sürümlü ve geri alınabilir bir script. Alembic mevcut sürümü
  `alembic_version` tablosunda tutar.
- **Hata sözleşmesi** — her hata yanıtı aynı JSON şekline sahiptir; böylece istemciler hataları tek yerde ele alır.

## 3. Adım adım ne inşa ettik

### 3.1 Ortamdan gelen ayarlar

**Dosyalar:** `src/config.py`, `.env.example`

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_prefix="YOGA_",
        extra="ignore",
    )

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"

    # Database
    database_url: str  # postgresql+asyncpg://user:pass@localhost:5432/yoga
    ...
    # Phase 1: simple admin token; real user auth comes with the agent phase
    admin_token: SecretStr
```

**Neden böyle**
- `env_file=BACKEND_DIR / ".env"` mutlak bir yol kullanır; böylece uygulamayı hangi dizinden başlatırsan
  başlat `.env`'i bulur (pytest, alembic ve uvicorn hepsi farklı yerlerden başlıyor).
- `env_prefix="YOGA_"` başka araçların değişkenleriyle çakışmayı önler (`DATABASE_URL` çok yaygın bir isim).
- `database_url` ve `admin_token`'ın **varsayılan değeri yok**: bunları unutmak, sessizce yanlış bir yere
  bağlanmak yerine açılışta net bir doğrulama hatasıyla sonuçlanır.
- `SecretStr`, token'ı loglardan ve `repr()` çıktısından uzak tutar — değeri almak için bilerek
  `.get_secret_value()` çağırman gerekir.
- `get_settings()` `@lru_cache` ile sarılı; `.env` dosyası bir kez okunur. Testler test veritabanına geçmek
  için cache'i temizler (`get_settings.cache_clear()`).

### 3.2 Veritabanı engine'i ve oturumlar

**Dosyalar:** `src/database/base.py`, `src/database/session.py`

```python
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
```

**Neden:** isimlendirme kuralı olmadan constraint isimlerini Postgres uydurur ve Alembic onları ileride
güvenilir şekilde silemez ya da yeniden adlandıramaz. Kuralla isimler tahmin edilebilir olur
(`fk_chunks_document_id_documents`).

```python
async def session_scope(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """One session per request. Committing is the service layer's responsibility;
    this only rolls back on error."""
    async with sessionmaker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
```

**Neden:**
- Oturum otomatik **commit etmez**. Bir iş işleminin ne zaman tamamlandığını ("bir dokümanı ve tüm
  chunk'larını yaz") yalnızca service katmanı bilir; transaction sınırı ona aittir.
- `build_sessionmaker` `expire_on_commit=False` ayarlar. Normalde commit'ten sonra SQLAlchemy nesneleri
  "bayat" işaretler ve bir sonraki erişimde yeniden yükler. Bu, async oturumların yapamadığı örtük bir I/O
  çağrısıdır. Yüklenmiş değerleri korumak `MissingGreenlet` hatalarını önler.
- `pool_pre_ping=True` havuzdaki bir bağlantıyı kullanmadan önce kontrol eder; Postgres yeniden
  başlatıldığında 500 hatası yerine bir yeniden deneme maliyeti olur.

**Tuzak:** SQLAlchemy'nin asyncio eklentisi `greenlet` ister. İlk Alembic çalıştırması
`ImportError: ... requires that the Python 'greenlet' library is installed` hatasıyla düştü. Çözüm
`sqlalchemy[asyncio]` kurmak (artık `requirements.txt`'te bu şekilde sabitlendi).

### 3.3 ORM modelleri

**Dosyalar:** `src/database/models/{enums,source,document,chunk,asset}.py`

Beş tablo: `sources → documents → chunks`, `documents → assets` ve chunk'ları figürlere bağlayan
`chunk_assets`. Tasarımın büyük kısmını üç ayrıntı taşır:

```python
FTS_EXPRESSION = (
    "setweight(to_tsvector('english', coalesce(section, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(asana_sanskrit, '') || ' ' || "
    "coalesce(asana_en, '')), 'A') || "
    "setweight(to_tsvector('english', content), 'B')"
)
...
    fts: Mapped[str] = mapped_column(TSVECTOR, Computed(FTS_EXPRESSION, persisted=True))
```
(`src/database/models/chunk.py`)

**Neden:** *generated* (üretilmiş) bir sütunu Postgres her insert/update'te kendisi hesaplar; böylece tam
metin indeksi içerikten asla kopamaz. Bölüm adları ve poz adları `A` ağırlığı, gövde metni `B` alır:
"Cautions" ya da "Vrksasana" araması önce başlık eşleşmelerini üste çıkarmalı.

```python
        # Public product: source figures must never be shown to end users
        CheckConstraint(
            "kind <> 'source_figure' OR user_visible = false", name="source_not_visible"
        ),
```
(`src/database/models/asset.py`)

**Neden:** kitabın figürleri telifli. "Asla görünmez" kuralını bir veritabanı constraint'i olarak yazmak,
gelecekteki hiçbir Python hatasının onları açığa çıkaramayacağı anlamına gelir — insert/update işleminin
kendisi reddedilir.

`chunk_id`'nin **varsayılan değeri yok** — Faz 2'de deterministik bir `uuid5` olarak hesaplanacak; aynı
içeriği yeniden ingest etmek aynı id'yi üretir (idempotency).

**Reddedilen alternatif:** `chunks.embedding` sütunu. Ayrı bir `chunk_embeddings` tablosu (Faz 5), A/B
değerlendirmesi için iki embedding modelinin yan yana yaşamasına izin verir.

### 3.4 Alembic migration'ları

**Dosyalar:** `alembic.ini`, `migrations/env.py`, `migrations/versions/20261130_f17684f0fa2f_initial_schema.py`

```python
def _database_url() -> str:
    # Tests can point to another database with -x db_url=...
    return context.get_x_argument(as_dictionary=True).get("db_url") or get_settings().database_url
```

**Neden:** aynı migration kodu hem `yoga` (geliştirme) hem `yoga_test` (testler) üzerinde çalışır; URL bir
parametredir. `alembic.ini` içine sabit yazılmaz, yazılsaydı şifre git'e sızardı.

Migration'ın çoğunu autogenerate yazdı. Onun bilemeyeceği iki şey elle eklendi:

```python
    # PG13+ "trusted" extensions: the DB owner can create them without superuser
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
...
    # drop_table does not drop enum types
    for enum_name in ("chunk_asset_role_t", "asset_kind_t", "doc_status_t",
                      "posture_group_t", "collection_t"):
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")
```

**Neden:** enum temizliği olmadan `downgrade` sonrası `upgrade` "type already exists" hatasıyla düşer.
Gidiş-dönüşü (`upgrade → downgrade → upgrade`) ve `alembic check`'i (modeller == şema) doğruladık.

### 3.5 Hata sözleşmesi, sağlık kontrolleri, admin koruması

**Dosyalar:** `src/core/errors.py`, `src/api/routers/health.py`, `src/api/deps.py`

```python
class DomainError(Exception):
    code = "domain_error"
    http_status = status.HTTP_400_BAD_REQUEST
...
class NotFoundError(DomainError):
    code = "not_found"
    http_status = status.HTTP_404_NOT_FOUND
```

**Neden:** service'ler FastAPI'den hiçbir şey import etmeden `NotFoundError("chunk not found")` fırlatır.
Tek bir handler her domain hatasını `{"error": {"code": ..., "message": ...}}` biçimine çevirir. Bu,
`ARCHITECTURE.md`'deki "service'ler HTTP bilmez" kuralını uygulanabilir kılar.

`/health` "süreç ayakta mı" sorusunu, `/health/ready` ise "iş yapabilir mi" sorusunu cevaplar: DB'ye
ulaşılıyor mu, gerekli eklentiler var mı, bir migration uygulanmış mı. Hazır değilse **503** döner; load
balancer'lar ve deploy script'leri bunu bekler.

```python
async def require_admin(
    settings: SettingsDep,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> None:
    expected = settings.admin_token.get_secret_value()
    if x_admin_token is None or not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid admin token")
```

**Neden `secrets.compare_digest`:** düz `==` ilk farklı karakterde durur; yanıt süresi token'ın ne kadarının
doğru olduğunu sızdırır (timing attack). `compare_digest` sabit sürede çalışır.

### 3.6 Gerçek Postgres'e karşı testler

**Dosyalar:** `tests/conftest.py`, `tests/integration/test_health.py`, `tests/unit/test_admin_auth.py`

```python
    if url == get_settings().database_url:
        pytest.exit("Test database must differ from the development database", returncode=2)
```

**Neden:** test oturumu `alembic downgrade base` çalıştırır, yani her tabloyu siler. Bu koruma, yanlış
yapılandırılmış bir `.env` yüzünden geliştirme veritabanını silmeyi imkânsız kılar.

**Reddedilen alternatif:** testler için SQLite. Şemamız Postgres'e özgü özellikler kullanıyor (generated
`tsvector`, GIN indeksleri, enum'lar, `ARRAY`, ileride pgvector); SQLite testleri başka bir veritabanını test
etmiş olurdu.

## 4. Kendin doğrula

```bash
cd backend
.venv/bin/alembic upgrade head          # şema güncel
.venv/bin/alembic check                 # "No new upgrade operations detected."
.venv/bin/python -m pytest -q           # hepsi yeşil
.venv/bin/uvicorn main:app --workers 1 --port 8000 &
curl -s localhost:8000/api/v1/health/ready
# {"status":"ok","database":true,"extensions":{"pg_trgm":true,"unaccent":true,"vector":false},...}
curl -s localhost:8000/api/v1/nope     # {"error":{"code":"http_error","message":"Not Found"}}
```

## 5. Alıştırmalar

1. `session_scope` neden `commit()` çağırmıyor?
2. Migration'ın `downgrade` kısmından `DROP TYPE` döngüsünü silersen ne bozulur?
3. `vector` eklentisi `/health/ready`'de neden raporlanıyor ama henüz zorunlu değil?
4. Bu makinede neden tek uvicorn worker çalıştırıyoruz?

<details><summary>Cevaplar</summary>

1. Transaction sınırı bir iş kararıdır; bir iş biriminin ne zaman tamamlandığını yalnızca service bilir.
2. İkinci `upgrade` düşer: `CREATE TYPE collection_t` → "type already exists".
3. pgvector henüz kurulu değil; vektör tablosu Faz 5'te geliyor ve o zaman zorunlu hale geliyor.
4. Her worker, embedding modelinin (Faz 5) kendi kopyasını tutan ayrı bir süreçtir — RAM ikiye katlanır.
</details>

## 6. Faz özeti

Şu an var olanlar: ayarlar, async DB katmanı, FTS ve güvenlik constraint'leriyle 5 tablo, geri alınabilir
migration'lar, hata sözleşmesi, sağlık kontrolleri, admin koruması, şemayı ayrı bir veritabanında sıfırdan
kuran test altyapısı. Ertelenenler: pgvector + `chunk_embeddings` (Faz 5), gerçek kullanıcı auth'u (agent
fazı). Faz 1, `documents`, `chunks` ve `assets` tablolarını dolduracak veriyi üretir.
