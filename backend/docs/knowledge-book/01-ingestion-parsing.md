# Faz 1 — Ingestion I: ayrıştırma ve figürler

> Durum: tamam · Son güncelleme: 2026-11-30 · Plan: backend/plan.md#phase-1--ingestion-i-parsing--figures-no-db-

## 1. Problem

Elimizde yoganın anatomisini anlatan bir kitaptan 72 PDF var (204 sayfa). RAG için her sayfadan iki şey
lazım:

1. **Temiz metin**, yapıya göre ayrılmış (poz adı, bölüm başlıkları) — Faz 2 bunu chunk'lara çevirir.
2. **Her figür bir görsel olarak, kas etiketleriyle birlikte**, gösterdiği poza bağlı şekilde.

Akla ilk gelen yaklaşım — "metni çıkar, resimleri çıkar" — bu kitapta işe yaramıyor. Vrksasana sayfasına
`pdfimages -list` ve `pdftotext` ile bakınca nedeni görüldü:

```
page   num  type   width height  enc   x-ppi
   1     0 image     317   610   jpeg    96      <- çizim küçük bir JPEG
```
```
                    Psoas major
                       Iliacus          <- kas isimleri metin akışında,
   Tensor                  Pectineus        gövde paragraflarının arasına dağılmış
   fascia lata
```

Anatomik çizim raster bir JPEG; ama **kas isimleri ve kaslara uzanan bağlantı çizgileri (leader line),
resmin üstüne çizilmiş vektör nesneler**. Dolayısıyla:

- JPEG'i çıkarmak sana etiketsiz bir çizim verir, ve
- metni çıkarmak etiketleri gövde metnine karıştırıp her chunk'ı kirletir.

Çözüm, her figürü parçalarından yeniden kurmak ve sayfanın o bölgesini tek bir resim olarak render etmek:

```
figür bölgesi = resim bbox'ı ∪ resme dokunan leader line'lar ∪ uçlarındaki etiket satırları
```

## 2. Temel kavramlar

- **PDF noktası (point) ve koordinatlar.** 1 pt = 1/72 inç; buradaki bir sayfa 504 × 720 pt. PDF'in kendisi
  orijini **sol alta** koyar; pdfplumber bunu **sol üste** çevirir (`top` aşağı doğru büyür). Bizim tüm
  kodumuz pdfplumber'ın kuralını kullanır; geri dönüşüm yalnızca render ederken (pdfium) gerekir.
- **bbox** — sınırlayıcı kutu: `(x0, top, x1, bottom)`.
- **Raster ve vektör.** Raster resim piksellerden oluşur (JPEG); vektör nesneler (metin, çizgi) her
  çözünürlükte yeniden çizilebilen talimatlardır. Etiketlerin 300 DPI'da jilet gibi, çizimin ise hafif
  yumuşak çıkmasının sebebi bu: çizimin kaynak pikselleri sadece 96 ppi.
- **Leader line (bağlantı çizgisi)** — bir etiketten adını verdiği kasa uzanan ince çizgi.
- **İçerik adresleme (content addressing)** — bir dosyayı, byte'larının hash'iyle (`sha256`) adlandırmak.
  Aynı içerik → aynı isim; yeniden çalıştırmak asla kopya üretmez.

## 3. Adım adım ne inşa ettik

```mermaid
flowchart LR
    PDF --> L["layout.py<br/>satırlar, roller, resimler,<br/>çerçeveler, çizgiler"]
    L --> F["figures.py<br/>çerçeveli figürler,<br/>altyazı blokları,<br/>serbest figürler + etiketler"]
    F --> R["render.py<br/>300 DPI bölge,<br/>yabancı metni maskele,<br/>sha256 PNG"]
    L --> B["pipeline.py<br/>gövde satırları =<br/>hepsi − etiketler − altyazılar − sayfa süsü"]
    R --> J["ParsedDocument JSON"]
    B --> J
```

### 3.1 Sinyali bulmak: kod yazmadan önce ölç

Ayrıştırıcıyı yazmadan önce 72 dosyanın tamamında fontları pdfplumber ile taradık:

```
31142 ('Syntax-Roman', 11.0)    <- gövde metni
 2594 ('Syntax-Roman', 9.0)     <- etiketler ... ama altyazılar, sayfa başlıkları, yan kutular da
  702 ('Syntax-Bold', 14.0)     <- bölüm başlıkları
```

Font boyutu tek başına **yetmiyordu**: 9 pt'lik 212 kelime herhangi bir resimden 40 pt'den daha uzaktaydı
("Yoga anatomY" gibi sayfa başlıkları, altyazılar, yan kutu metinleri). Renklere ve çizim nesnelerine bakmak
temiz bir sinyal verdi:

| Öğe | PDF'te nasıl kodlanmış |
|---|---|
| Kas etiketi | 9 pt, koyu gri `(0.153, 0.145, 0.145)` |
| Figür altyazısı | 9 pt, teal `(0.314, 0.522, 0.584)` |
| Bölüm başlığı | 14 pt, mavi `(0.0, 0.357, 0.42)` |
| Figür çerçevesi | teal kenarlı bir dikdörtgen (birkaç sayfada başlık mavisi) |
| Leader line | bir `line` (veya `curve`) nesnesi; Vrksasana sayfasında 13 etikete 13 çizgi |

**Ders:** tek bir yayınevinden gelen bir dokümanı ayrıştırırken dizgicinin kurallarını ara (fontlar, renkler,
çizim nesneleri). Bunlar genel amaçlı yerleşim (layout) modellerinden çok daha güvenilirdir.

### 3.2 Geometri yardımcıları

**Dosyalar:** `src/ingestion/geometry.py` (yeni)

```python
@dataclass(frozen=True, slots=True)
class BBox:
    x0: float
    top: float
    x1: float
    bottom: float
    ...
    def distance_to_point(self, p: Point) -> float:
        """0 if the point is inside, otherwise the Euclidean distance to the box."""
        x, y = p
        dx = max(self.x0 - x, 0, x - self.x1)
        dy = max(self.top - y, 0, y - self.bottom)
        return math.hypot(dx, dy)
```

**Neden:** figür tespitindeki her kural geometrik bir sorudur ("bu çizgi ucu o etikete yakın mı?", "bu
altyazı o figürün altında mı?"). Bu soruları küçük, değiştirilemez (frozen) tek bir sınıfta toplamak
kuralları okunur ve birim test edilebilir yapar. `max(a - x, 0, x - b)` "bir aralığa uzaklık" için standart
hiledir: içerideyken 0, dışarıdayken iki taraftan da pozitif.

### 3.3 Sayfa yerleşim modeli

**Dosyalar:** `src/ingestion/layout.py` (yeni)

Yerleşim adımı bir pdfplumber sayfasını düz veriye çevirir: **rolü** belirlenmiş `TextLine`'lar, resim
bbox'ları, çerçeveler ve çizgi segmentleri. Sonraki her şey yalnızca bu model üzerinde çalışır; böylece
figür mantığı gerçek PDF olmadan test edilebilir.

```python
def _classify(line: TextLine, page_height: float) -> TextRole:
    if line.bbox.bottom <= HEADER_ZONE_PT or line.bbox.top >= FOOTER_ZONE_PT * page_height / 720:
        return TextRole.furniture
    if color_close(line.color, HEADING_BLUE):
        return TextRole.heading
    if line.size <= SMALL_TEXT_MAX_PT:
        if color_close(line.color, ACCENT_TEAL):
            return TextRole.caption
        return TextRole.small_dark
    return TextRole.body
```

**Neden:** bu, 3.1'de ölçülen sinyalin koda dökülmüş hali. `small_dark` bilinçli olarak "etiket" değil
"etiket adayı" demek: dipnotlar ve yan kutu metinleri de küçük ve koyu; kararı bir sonraki adımdaki geometri
verir. `furniture` (sayfa başlıkları, sayfa numaraları) erkenden ayıklanır — basılı sayfa numarası atıf için
yine de buradan okunur (`_find_book_page`).

Kelimeler bir boşluk kuralıyla satırlara gruplanır:

```python
            gap = w["x0"] - prev["x1"]
            if not (same_line and same_style and -1 <= gap <= 0.9 * w["size"]):
                flush()
```

**Neden:** iki etiket, figürün iki karşı tarafında tam olarak aynı yükseklikte durabilir ("Triceps" …
"Psoas"). Normal bir kelime boşluğu font boyutunun ~0.25–0.5 katıdır; 0.9 katından büyük bir boşluk yeni bir
satır demektir.

### 3.4 Figür tespiti

**Dosyalar:** `src/ingestion/figures.py` (yeni)

Kitapta iki figür türü var:

- **çerçeveli (framed)** — içinde bir veya birden fazla resim, etiketler ve bir altyazı olan bir dikdörtgen
  (ör. Tadasana'nın ayak figürleri). Kolay: çerçevenin içindeki her şey ona aittir.
- **serbest (free)** — etrafında etiketler olan bir resim (çoğu poz çizimi). Zor: etiketler resmin *dışında*
  durur (ör. "Tensor" x = 139'da başlarken resim x = 154'te başlıyor).

#### 3.4.1 Hangi çizgi hangi etikete ait — en yakın kazanır

İlk sürüm: "bir çizgi ucu 6 pt içindeyse, satır o çizginin sahibidir". Vrksasana için çıktı:

```
['Psoas major', ..., 'Tibialis', 'anterior', 'Soleus']     <- "Tibialis anterior" ikiye bölünmüş
```

Gerçek koordinatlara bakarak hata ayıklama nedenini gösterdi:

```
LINE 16 Tibialis  {'x0': 184.5, 'top': 500.85, 'x1': 210.1, 'bottom': 509.85}
LINE 17 anterior  {'x0': 184.5, 'top': 510.85, 'x1': 214.5, 'bottom': 519.85}
SEG [(214.0, 508.3), (240.5, 508.3)]
```

(214.0, 508.3) ucu "Tibialis"e 3.9 pt, "anterior"a 2.6 pt uzaklıkta — ikisi de 6 pt içinde, bu yüzden iki satır
da ayrı etiket gibi göründü. Çözüm: her ucu **tek bir en yakın** satıra vermek.

```python
def leader_owners(lines: list[TextLine], points: list[tuple[float, float]]) -> set[int]:
    owners: set[int] = set()
    for p in points:
        best: tuple[float, int] | None = None
        for ln in lines:
            d = ln.bbox.distance_to_point(p)
            if d <= LABEL_TOUCH_PAD and (best is None or d < best[0]):
                best = (d, ln.id)
        if best is not None:
            owners.add(best[1])
    return owners
```

#### 3.4.2 Çok satırlı etiketler — her etikete bir çizgi

"En yakın kazanır" kuralıyla bile "Tibialis" ayrı kaldı: çizginin sahibi "anterior"du ve eski kural "kendi
çizgisi olan bir satır başka bir etikete katılamaz" diyordu. Kitaba uyan kural şu:
**bir etiket en fazla bir çizgi sahibi satır içerir; çizgisi olmayan satırlar en yakın komşu etikete katılır.**

```python
    owners = leader_owners(lines, leader_points)
    seed_ids = {ln.id for ln in seeds}
    groups: list[list[TextLine]] = [[ln] for ln in seeds if ln.id in owners]
    assigned = {ln.id for g in groups for ln in g}

    def attach_leaderless() -> None:
        changed = True
        while changed:
            changed = False
            for cand in lines:
                if cand.id in assigned or cand.id in owners:
                    continue
                best: tuple[float, list[TextLine]] | None = None
                for group in groups:
                    for member in group:
                        step = abs(cand.bbox.top - member.bbox.top)
                        if 0 < step <= CONTINUATION_MAX_STEP and cand.bbox.x_overlap(member.bbox) > 0:
                            if best is None or step < best[0]:
                                best = (step, group)
                if best is not None:
                    best[1].append(cand)
                    assigned.add(cand.id)
                    changed = True
```

**Her koşul neden var:**
- `step <= 12` — 9 pt yazının satır aralığı 10 pt; "Vastus lateralis" ile "Vastus medialis" arasında 26 pt
  var, ayrı kalırlar.
- `x_overlap > 0` — devam satırları yan yana değil, alt alta durur.
- `cand.id in owners → atla` — kendi çizgisi olan bir satır kendi başına bir etikettir.
- `while changed` döngüsü üç satırlı etiketlerin satır satır büyümesine izin verir.

Düzeltmeden sonraki sonuç: Vrksasana s.46 → kitapta basılı olan 13 ismin tam olarak 13'ü; Tadasana'nın dört
katmanlı ayak figürü → üç satırlık "Flexor digitorum brevis" dahil 11 etiketin hepsi.

#### 3.4.3 Altyazılar — üç yerleşim

İlk altyazı kuralı ("figürün hemen altındaki teal metin") 15 altyazıyı sahipsiz bıraktı. Tüm korpusun raporu
üç yerleşime işaret etti:

| Yerleşim | Örnek | Eklenen kural |
|---|---|---|
| altyazı figür bölgesinin *içinde* | Apanasana "Exhale." | bölgenin içindeki altyazıları kabul et |
| altyazı figürün *yanında* | giriş: "Figure 1.2 Solid and liquid …" | numaralı altyazılar 80 pt'ye kadar uzakta olabilir |
| teal numara + **koyu** metin | "Figure 1.2" teal, cümle koyu gri | numaralı bloklar koyu satırları içine alabilir |

Bu yüzden altyazılar etiketlerden **önce, bloklar halinde** kurulur — aksi halde koyu renkli altyazı cümlesi
etiket sanılırdı:

```python
                if ln.id in used or (ln.role is TextRole.small_dark and not numbered):
                    continue
                if _NUMBERED_CAPTION.match(ln.text):
                    continue  # "Figure N.N" always starts its own block
                # Same-row continuation only from the block's first row, so two
                # captions printed side by side in two columns stay separate.
                first_row = [m for m in block if abs(m.bbox.top - start.bbox.top) <= 3]
```

İki hata daha testlerle değil, **çıktıyı okuyarak** yakalandı:
- "Figure 2.2 … Figure 2.3 …" tek bir altyazıda birleşti — yan yana basılmış iki altyazı. Yukarıdaki iki
  korumayla düzeldi.
- "(a)", "Changes in abdominal shape"in önüne atladı — italik bir parça satırının geri kalanından 0.4 pt daha
  yukarıda duruyor, bu yüzden `(top, x0)` sıralaması onu öne koydu. Sıralamadan önce satırları kümeleyerek
  düzeldi:

```python
def reading_order(lines: list[TextLine], row_tolerance: float = 3.0) -> list[TextLine]:
    rows: list[list[TextLine]] = []
    for ln in sorted(lines, key=lambda ln: ln.bbox.top):
        if rows and abs(ln.bbox.top - rows[-1][0].bbox.top) <= row_tolerance:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    return [ln for row in rows for ln in sorted(row, key=lambda ln: ln.bbox.x0)]
```

### 3.5 Bölgeyi render etmek

**Dosyalar:** `src/ingestion/render.py` (yeni)

```python
        crop = (
            max(box.x0, 0.0),
            max(page_h - box.bottom, 0.0),
            max(page_w - box.x1, 0.0),
            max(box.top, 0.0),
        )
        bitmap = page.render(scale=dpi / 72, crop=crop)
```

**Neden:** pdfium'un `crop` parametresi "her kenardan kaç nokta kesilecek" demektir ve PDF'in sol-alt
kuralıyla `(left, bottom, right, top)` sırasındadır. Bizim bbox'ımız sol-üst kuralında; bu yüzden `bottom`,
`page_h - box.bottom` olur. `scale = dpi / 72` çünkü bir PDF noktası 1/72 inçtir.

**Yabancı metni maskelemek.** İlk kırpımların bir köşesinde "…ation and Level" görünüyordu — JPEG'in geniş beyaz
kenar boşlukları sonraki başlığın üstüne taşıyor. Kırpımla örtüşen ama *bu* figüre ait olmayan her metin
satırı, render sonrasında beyaza boyanır (`pipeline.py`):

```python
                own = {*fig.label_line_ids, *fig.caption_line_ids}
                mask = [
                    ln.bbox
                    for ln in layout.lines
                    if ln.id not in own and ln.bbox.intersects(fig.bbox.pad(4.0))
                ]
```

İlk sürüm yalnızca *hiçbir* figüre ait olmayan metni maskeliyordu; komşu bir figürün altyazısı ("Figure 2.7 …")
yine sızdı. Doğru kural "hiç kimsenin değil" değil, "benim değil".

**İçerik adresli depolama:**

```python
def asset_relpath(sha256: str) -> Path:
    return Path("assets") / sha256[:2] / f"{sha256}.png"
```
`save_png` önce geçici bir dosyaya yazar, sonra onu yeniden adlandırır (`tmp.replace(target)`). Yeniden
adlandırma atomiktir; çökme olsa bile son isim altında yarım yazılmış bir PNG kalmaz.

**Reddedilen alternatifler:**
- *PyMuPDF* — en rahat API, ama AGPL lisanslı; kapalı kaynak ticari bir ürün onu kullanamaz.
- *Gömülü JPEG'i çıkarmak* — etiketleri kaybeder (asıl mesele bu).
- *Ayrıştırmada Docling* — çalışır ama ihtiyacımız olmayan yerleşim modellerini çalıştırır; bu kitabın dizgi
  kuralları kesin bir sinyal veriyor. Docling bu korpusta ölçülmedi; `src/eval/` içinde kalıyor.

### 3.6 Manifest, pipeline ve CLI

**Dosyalar:** `src/ingestion/manifest.py`, `src/ingestion/pipeline.py`, `src/ingestion/cli.py` (yeni)

- **Manifest** metadata'yı dosya yollarından çıkarır: `1_Ayakta` klasörü → `posture_group=standing`,
  `046_Vrksasana_...pdf` → sayfa ipucu 46. Bilinmeyen klasörler tahmin edilmez, hata fırlatır.
- **Pipeline** her PDF için bir `ParsedDocument` (pydantic) üretir. Gövde satırları "sayfa süsü, etiketler ve
  altyazılar dışındaki her şey"dir. Hiçbir figürün sahiplenmediği altyazılar gövdede kalır ve bir uyarı
  üretir; böylece metin asla sessizce kaybolmaz.
- **CLI**'daki `parse` komutu veritabanına hiç dokunmaz — `ingest` komutu Faz 2'de gelecek. Bozuk bir dosya
  çalışmayı durdurmaz; hatalar `report.json`'da toplanır.

```python
        try:
            doc = parse_document(src, asset_root=out_dir, dpi=args.dpi)
        except Exception as exc:  # keep going; one broken file must not hide the others
            failures.append({"file": src.rel_path, "error": repr(exc)})
```

### 3.7 Telifli veri olmadan testler

**Dosyalar:** `tests/fixtures/make_pdf.py`, `tests/unit/test_ingestion_*.py`,
`tests/integration/test_ingestion_parse.py` (yeni)

Gerçek PDF'ler repoya giremez; bu yüzden entegrasyon testi **bir PDF'i elle yazar** — hiçbir kütüphane
kullanmadan, ham PDF operatörleriyle:

```python
def _line(x0: float, y0: float, x1: float, y1: float) -> str:
    return f"{DARK} RG 0.75 w {x0} {y0} m {x1} {y1} l S\n"
```
(`RG` = çizgi rengi, `w` = çizgi kalınlığı, `m` = şuraya git, `l` = şuraya çiz, `S` = çizgiyi çek)

Zor durumları yeniden üretir: tek çizgili iki satırlık bir etiket, 26 pt aşağıda kendi çizgisi olan ayrı bir
etiket, teal bir altyazı, bir başlık, bir sayfa başlığı ve bir sayfa numarası. Birim testler Vrksasana
sayfasındaki gerçek koordinatları kullanır (ör. `(214.0, 508.3)` ucu); bir gerileme olursa kitaptaki aynı
duruma işaret eder.

**Testlerin yakaladığı tuzak:** fixture sayfa numarasını önce `y = 60`'a koydu, yani
`top = 720 − 60 − 10 = 650` — alt bilgi bölgesinin (`top ≥ 672`) dışında, bu yüzden gövde metnine sızdı. Kod
doğruydu; yanlış olan fixture'dı. Numarayı gerçek konumuna (`top ≈ 685`) taşımak sorunu çözdü. Herhangi birini
değiştirmeden önce, hatalı olanın test mi yoksa kod mu olduğunu kontrol et.

## 4. Kendin doğrula

```bash
cd backend
.venv/bin/python -m src.ingestion.cli parse data/1_Ayakta/046_Vrksasana_Tree_Pose.pdf
python3 -c "import json; d=json.load(open('out/parse/1_Ayakta/046_Vrksasana_Tree_Pose.json')); print(d['figures'][0]['labels'])"
# ['Psoas major', 'Iliacus', 'Pectineus', 'Tensor fascia lata', 'Adductor longus', 'Sartorius',
#  'Rectus femoris', 'Vastus lateralis', 'Gracilis', 'Vastus medialis', 'Gastrocnemius',
#  'Tibialis anterior', 'Soleus']
.venv/bin/python -m src.ingestion.cli parse data/         # tüm korpus, ~30 sn
# "figures": 232, "labels": 733, "captions": 87, "warnings": 3, "peak_rss_mb": ~280
.venv/bin/python -m pytest -q tests/unit/test_ingestion_figures.py -v
```
`out/parse/assets/` altından birkaç PNG aç — etiketler net olmalı ve komşu metin görünmemeli.

Tüm korpus sonuçları (2026-11-30): 72/72 dosya, 204 sayfa, 232 figür (91'inin etiketi yok — gözle kontrol
edildi: düz poz çizimleri ve şemalar), 733 etiket, 87 altyazı, 3 uyarı, 26–31 sn, en yüksek RAM ~280 MB,
~32 MB PNG.

## 5. Alıştırmalar

1. Etiketleri neden yalnızca font boyutuyla ayırt edemeyiz?
2. Bir çizgi ucu A satırına 3.9 pt, B satırına 2.6 pt uzaklıkta. Son kurallara göre çizginin sahibi hangisi
   ve A yine de B ile aynı etikette olabilir mi?
3. Altyazı blokları neden etiket gruplamadan *önce* kuruluyor?
4. Maskeleme kuralı neden "hiçbir figüre ait değil" yerine "bu figüre ait değil" kullanıyor?
5. 504×720'lik bir sayfadaki `x0=154, top=128, x1=391, bottom=585` bbox'ını pdfium'un crop demetine çevir
   (dolgu yok).

<details><summary>Cevaplar</summary>

1. Altyazılar, sayfa başlıkları, yan kutu metinleri ve dipnot işaretleri de 9 pt veya daha küçük; renk ve
   geometri (çizgiler, çerçeveler) gerekiyor.
2. Sahibi B (en yakın). A'nın çizgisi yok, B'nin 10 pt üstünde ve yatayda örtüşüyor; bu yüzden B'nin etiketine
   katılır.
3. Giriş bölümünde altyazı cümleleri tıpkı etiketler gibi koyu ve 9 pt; önce onları sahiplenmek, bir figüre
   "etiket" olarak yapıştırılmalarını engeller.
4. Komşu bir figürün altyazısı *bir* figüre aittir ama bu figüre değil — yine de bu kırpımda görünmemeli.
5. `(154, 720 − 585, 504 − 391, 128)` = `(154, 135, 113, 128)`.
</details>

## 6. Faz özeti

**Şu an var olanlar:** her PDF'i rolü belirlenmiş temiz metin satırlarına ve etiketli, içerik adresli figür
PNG'lerine dönüştüren deterministik bir ayrıştırıcı ve bir rapor. Üretilmiş bir PDF üzerinde uçtan uca
çalışan test dahil 31 test.

**Bilinen eksikler:** 3 giriş altyazısı ("Figure 1.12", "1.16", "2.15") figürlerine bağlanmıyor ve bir
uyarıyla gövde metninde kalıyor; 7 pt'lik dipnotlar `small_dark` rolüyle gövde metninde duruyor (onlara ne
olacağına Faz 2 karar verecek).

**Geç düzeltme:** bu bölümü yazarken "bazı çerçeveler çizgilerle çizilmiş" iddiası kontrol edilince yanlış
çıktı: Salamba Sarvangasana çerçeveleri *dikdörtgen*, ama teal yerine başlık mavisiyle çizilmiş. `layout.py`
artık iki rengi de kabul ediyor. İddiaları yazıya dökmeden önce dosyaya karşı doğrula.

**Faz 2'yi besler:** chunker `ParsedDocument.pages[].lines`'ı okur (başlıklar zaten etiketlenmiş durumda) ve
`figures[]`'ı aynı sayfalardaki poz/varyasyon chunk'larına bağlar.
