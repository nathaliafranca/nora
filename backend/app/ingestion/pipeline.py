"""Ingestion pipeline: file -> text -> chunks -> embeddings -> Qdrant + Postgres -> active.

The rule that matters most: a new version only becomes active AFTER it was fully indexed,
and the switch happens in a single database transaction. If anything fails, the version is
marked `error` and the previously active version keeps answering questions.
"""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.chunking import chunk_blocks
from app.ingestion.extract import UnsupportedFileError, extract_blocks
from app.models import Chunk, DocumentVersion, IndexingStatus, new_id, utcnow
from app.rag.vector_store import VectorPoint
from app.services import Services

log = logging.getLogger("nora.ingestion")

EMBED_BATCH = 32


class IngestionError(RuntimeError):
    """A failure whose message is safe to show to HR."""


def process_version(services: Services, version_id: str) -> None:
    """Index one document version. Runs in the background after an upload."""
    with services.session_factory() as db:
        version = db.get(DocumentVersion, version_id)
        if version is None:
            return
        version.indexing_status = IndexingStatus.PROCESSING
        version.error_message = None
        db.commit()

        try:
            drafts = _extract_and_chunk(services, version)
            chunks = _embed_and_store(services, version, drafts)
            _activate(db, version, chunks)
            log.info("indexed version %s (%d chunks)", version_id, len(chunks))
        except Exception as exc:
            db.rollback()
            try:
                services.vector_store.delete_version(version_id)  # remove partial vectors
            except Exception:
                log.exception("could not clean vectors of failed version %s", version_id)
            version = db.get(DocumentVersion, version_id)
            if version is None:
                return
            version.indexing_status = IndexingStatus.ERROR
            if isinstance(exc, IngestionError | UnsupportedFileError):
                version.error_message = str(exc)
            else:
                log.exception("ingestion failed for version %s", version_id)
                version.error_message = "Falha técnica no processamento. Tente reprocessar."
            db.commit()
            return

    _drop_superseded_vectors(services, version_id)


def _extract_and_chunk(services: Services, version: DocumentVersion):
    data = services.storage.read(version.file_path)
    blocks = extract_blocks(data, version.mime_type)
    drafts = chunk_blocks(
        blocks, services.settings.chunk_size_words, services.settings.chunk_overlap_words
    )
    if not drafts:
        raise IngestionError(
            "Nenhum texto foi encontrado no arquivo (um PDF escaneado precisa de OCR)."
        )
    return drafts


def _embed_and_store(services: Services, version: DocumentVersion, drafts) -> list[Chunk]:
    chunks = [
        Chunk(
            id=new_id(),
            version_id=version.id,
            chunk_index=i,
            text=d.text,
            page=d.page,
            section=d.section,
            word_count=d.word_count,
        )
        for i, d in enumerate(drafts)
    ]
    points: list[VectorPoint] = []
    for start in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[start : start + EMBED_BATCH]
        vectors = services.embedder.embed_documents([c.text for c in batch])
        points.extend(
            VectorPoint(c.id, v, version.id, version.document_id)
            for c, v in zip(batch, vectors, strict=True)
        )
    services.vector_store.upsert(points)
    return chunks


def _activate(db: Session, version: DocumentVersion, chunks: list[Chunk]) -> None:
    """One transaction: save chunks, mark indexed, and make it the active version."""
    db.add_all(chunks)
    version.indexing_status = IndexingStatus.INDEXED
    version.chunk_count = len(chunks)
    version.indexed_at = utcnow()

    document = version.document
    current = document.active_version
    # Never let an older version (e.g. a slow reprocess) replace a newer active one.
    if current is None or version.version_number >= current.version_number:
        document.active_version_id = version.id
    db.commit()


def _drop_superseded_vectors(services: Services, version_id: str) -> None:
    """Delete vectors of older versions of the same document.

    They are already excluded from search (only active versions are queried); this just
    keeps the index small. Their chunks stay in the database so old answers keep their
    citations.
    """
    with services.session_factory() as db:
        version = db.get(DocumentVersion, version_id)
        if version is None or version.document.active_version_id != version_id:
            return
        older = db.scalars(
            select(DocumentVersion.id).where(
                DocumentVersion.document_id == version.document_id,
                DocumentVersion.id != version_id,
            )
        ).all()
    for old_id in older:
        services.vector_store.delete_version(old_id)


def recover_interrupted(services: Services) -> int:
    """At startup, mark versions left half-processed by a crash or restart as errors."""
    with services.session_factory() as db:
        stuck = db.scalars(
            select(DocumentVersion).where(
                DocumentVersion.indexing_status.in_(
                    [IndexingStatus.PENDING, IndexingStatus.PROCESSING]
                )
            )
        ).all()
        for version in stuck:
            version.indexing_status = IndexingStatus.ERROR
            version.error_message = "Processamento interrompido. Use 'Reprocessar'."
        db.commit()
        return len(stuck)
