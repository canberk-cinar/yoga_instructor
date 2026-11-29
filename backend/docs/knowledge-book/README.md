# Knowledge Book — Yoga Instructor Backend

Bu kod tabanı için bir çalışma kitabı. Her bölüm `backend/plan.md`'deki bir fazı takip eder ve şunları
anlatır: **hangi kod eklendi, neden bu şekilde yazıldı, hangi alternatifler neden reddedildi ve bunu
kendin nasıl doğrularsın.** Ders kitabı gibi oku: kod sana *ne* olduğunu söyler, bu kitap *neden* olduğunu.

## Bu kitap nasıl okunur

1. Bir bölümü baştan sona bir kez oku: problem → kavramlar → adım adım inşa.
2. Bölümün bahsettiği dosyaları yanında aç. Her kod alıntısı repodan, dosya yoluyla birlikte kopyalanmıştır
   (kod ve kod yorumları repodaki gibi İngilizcedir).
3. "Kendin doğrula" bölümündeki komutları çalıştır. Çıktıyı görmek tasarımı kalıcı hale getirir.
4. Cevapları açmadan önce alıştırmaları dene.
5. Bilmediğin bir terim mi var? [glossary.md](glossary.md) dosyasına bak.

## Bölümler

| # | Bölüm | Durum | Tek cümlede |
|---|---|---|---|
| 0 | [İskelet](00-skeleton.md) | tamam | FastAPI uygulama fabrikası, async SQLAlchemy, Alembic, hata sözleşmesi, gerçek Postgres üzerinde testler |
| 1 | [Ingestion I — ayrıştırma ve figürler](01-ingestion-parsing.md) | tamam | 72 PDF'i, vektör etiketleri kaybetmeden temiz metin satırlarına ve etiketli figür kırpımlarına dönüştürmek |

Yardımcı dokümanlar: `backend/ARCHITECTURE.md` (yapı), `backend/plan.md` (fazlar ve bitiş kriterleri),
`backend/docs/test-reports/` (her adımın çalıştığının kanıtı).
