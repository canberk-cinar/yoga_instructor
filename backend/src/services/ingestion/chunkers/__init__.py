"""Pick the right chunker for a document and link its figures to chunks."""

from src.services.ingestion.chunkers.common import ChunkDraft
from src.services.ingestion.chunkers.pose import chunk_pose, link_pose_figures
from src.services.ingestion.chunkers.prose import chunk_prose, link_prose_figures
from src.services.ingestion.pipeline import ParsedDocument


def chunk_document(doc: ParsedDocument, source_id: str) -> tuple[list[ChunkDraft], list[tuple[int, list[int]]]]:
    """Returns (chunk drafts, figure links as (figure index, draft indexes))."""
    if doc.kind == "pose":
        drafts, _ = chunk_pose(doc, source_id)
        return drafts, link_pose_figures(doc, drafts)
    drafts = chunk_prose(doc, source_id)
    return drafts, link_prose_figures(doc, drafts)


__all__ = ["ChunkDraft", "chunk_document"]
