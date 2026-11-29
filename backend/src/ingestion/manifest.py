"""Discovers source PDFs and derives metadata from the folder layout.

    data/<N>_<Group>/<NNN>_<Sanskrit>_<English>.pdf   -> a pose file
    data/<N>_<Group>/00_Bolum_Girisi.pdf               -> a chapter introduction
    data/0_Giris/00_Giris_ve_Temel_Bolumler.pdf        -> the book introduction
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from src.database.models.enums import PostureGroup

FOLDER_TO_GROUP: dict[str, PostureGroup | None] = {
    "0_Giris": None,
    "1_Ayakta": PostureGroup.standing,
    "2_Oturarak": PostureGroup.seated,
    "3_Diz_Ustu": PostureGroup.kneeling,
    "4_Sirt_Ustu": PostureGroup.supine,
    "5_Yuz_Ustu": PostureGroup.prone,
    "6_Kol_Destekli": PostureGroup.arm_support,
}

_POSE_FILE = re.compile(r"^(?P<page>\d{3})_(?P<rest>.+)\.pdf$")


@dataclass(frozen=True, slots=True)
class SourceFile:
    path: Path  # absolute
    rel_path: str  # relative to data_dir, POSIX style (stable across machines)
    posture_group: PostureGroup | None
    kind: str  # "pose" | "chapter_intro" | "book_intro"
    book_page_hint: int | None  # from the file name; printed page numbers win if found


def describe(path: Path, data_dir: Path) -> SourceFile:
    rel = path.relative_to(data_dir)
    folder = rel.parts[0]
    if folder not in FOLDER_TO_GROUP:
        raise ValueError(f"Unknown folder {folder!r} for {rel}; add it to FOLDER_TO_GROUP")
    match = _POSE_FILE.match(path.name)
    if match:
        kind, page = "pose", int(match["page"])
    elif folder == "0_Giris":
        kind, page = "book_intro", None
    else:
        kind, page = "chapter_intro", None
    return SourceFile(
        path=path.resolve(),
        rel_path=rel.as_posix(),
        posture_group=FOLDER_TO_GROUP[folder],
        kind=kind,
        book_page_hint=page,
    )


def discover(target: Path, data_dir: Path) -> list[SourceFile]:
    """`target` may be one PDF or a directory (searched recursively)."""
    target = target.resolve()
    data_dir = data_dir.resolve()
    paths = [target] if target.is_file() else sorted(target.rglob("*.pdf"))
    return [describe(p, data_dir) for p in paths]
