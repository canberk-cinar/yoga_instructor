import enum


class Collection(enum.StrEnum):
    practice = "practice"
    health_evidence = "health_evidence"
    anatomy = "anatomy"
    classical = "classical"


class DocStatus(enum.StrEnum):
    active = "active"
    superseded = "superseded"
    quarantined = "quarantined"
    rejected = "rejected"


class PostureGroup(enum.StrEnum):
    """Kaynak klasör yapısından gelir (1_Ayakta → standing, ...)."""

    standing = "standing"
    seated = "seated"
    kneeling = "kneeling"
    supine = "supine"
    prone = "prone"
    arm_support = "arm_support"


class AssetKind(enum.StrEnum):
    source_figure = "source_figure"  # PDF'ten kırpılmış figür (kullanıcıya gösterilmez)
    generated = "generated"  # agent'ın ürettiği SVG (sonraki faz)


class ChunkAssetRole(enum.StrEnum):
    illustrates = "illustrates"
    caption_of = "caption_of"
