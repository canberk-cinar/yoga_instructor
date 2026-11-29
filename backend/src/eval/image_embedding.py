import json
import shutil
import traceback
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_DIR / "data"
OUT_DIR = BACKEND_DIR / "out"


def build_converter() -> DocumentConverter:
    opts = PdfPipelineOptions(
        do_ocr=False,                  # PDF dijital, OCR gereksiz
        generate_picture_images=True,  # bu olmadan pic.get_image() hep None döner
        images_scale=2.0,              # 1.0 ~ 72 dpi, 2.0 daha net
    )
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )


def save_pictures(doc, img_dir: Path) -> int:
    # Yeniden çalıştırmada eski görseller karışmasın
    if img_dir.exists():
        shutil.rmtree(img_dir)
    img_dir.mkdir(parents=True)

    meta = []
    for n, pic in enumerate(doc.pictures, start=1):
        img = pic.get_image(doc)
        if img is None:
            continue
        prov = pic.prov[0] if pic.prov else None
        page_no = prov.page_no if prov else 0
        file = f"p{page_no:03d}_{n:03d}.png"
        img.save(img_dir / file)
        meta.append({
            "file": file,
            "page": prov.page_no if prov else None,
            "bbox": list(prov.bbox.as_tuple()) if prov else None,
            "caption": pic.caption_text(doc),
            "width": img.width,
            "height": img.height,
        })

    (img_dir / "pictures.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return len(meta)


def read_pdfs(data_dir: Path = DATA_DIR, out_dir: Path = OUT_DIR):
    if not data_dir.is_dir():
        raise FileNotFoundError(f"data klasörü bulunamadı: {data_dir}")

    converter = build_converter()
    pdfs = sorted(data_dir.rglob("*.pdf"))
    print(f"{len(pdfs)} pdf bulundu")

    failed = []
    for pdf in pdfs:
        rel = pdf.relative_to(data_dir)
        target = out_dir / rel.with_suffix(".md")
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"okunuyor: {rel}")

        try:
            doc = converter.convert(str(pdf)).document

            target.write_text(doc.export_to_markdown(), encoding="utf-8")
            doc.save_as_json(target.with_suffix(".json"))

            n = save_pictures(doc, target.parent / f"{target.stem}_images")
            print(f"  {n} görsel kaydedildi")
        except Exception:
            traceback.print_exc()
            failed.append(str(rel))

    print(f"\nbitti: {len(pdfs) - len(failed)}/{len(pdfs)} başarılı")
    if failed:
        print("hata veren dosyalar:")
        for f in failed:
            print(f"  - {f}")


if __name__ == "__main__":
    print(f"data: {DATA_DIR}")
    print(f"out : {OUT_DIR}")
    read_pdfs()
