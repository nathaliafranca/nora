"""Retrieval: find the chunks a user is ALLOWED to see that best match a question.

Order of operations (security first):
1. Postgres answers "which versions may this user read?" -> active, published, and either
   public or restricted to the user's department.
2. Qdrant searches ONLY inside those versions.
3. Every hit is checked again against the allowed list (defense in depth) and against the
   minimum relevance score.
The LLM only ever sees what survives these steps.
"""

from dataclasses import dataclass

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from app.models import (
    Category,
    Chunk,
    Document,
    DocumentAccess,
    DocumentVersion,
    PublicationStatus,
    User,
)
from app.services import Services


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    score: float
    text: str
    page: int | None
    section: str | None
    document_id: str
    document_title: str
    version_number: int
    category: str


def allowed_version_ids(db: Session, user: User) -> list[str]:
    """Active versions of published documents this user may read."""
    restricted = exists().where(DocumentAccess.document_id == Document.id)
    same_department = exists().where(
        DocumentAccess.document_id == Document.id,
        DocumentAccess.department_id == user.department_id,
    )
    query = select(Document.active_version_id).where(
        Document.publication_status == PublicationStatus.PUBLISHED,
        Document.active_version_id.is_not(None),
        or_(~restricted, same_department) if user.department_id else ~restricted,
    )
    return [vid for vid in db.scalars(query).all() if vid]


def retrieve(services: Services, db: Session, user: User, question: str) -> list[RetrievedChunk]:
    settings = services.settings
    allowed = allowed_version_ids(db, user)
    if not allowed:
        return []
    vector = services.embedder.embed_query(question)
    hits = services.vector_store.search(vector, allowed, settings.top_k)
    hits = [h for h in hits if h.score >= settings.min_relevance]
    if not hits:
        return []

    allowed_set = set(allowed)
    rows = db.execute(
        select(Chunk, DocumentVersion, Document, Category)
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .join(Category, Document.category_id == Category.id)
        .where(Chunk.id.in_([h.chunk_id for h in hits]))
    ).all()
    by_id = {chunk.id: (chunk, version, doc, cat) for chunk, version, doc, cat in rows}

    results: list[RetrievedChunk] = []
    for hit in hits:  # keep Qdrant's ranking order
        row = by_id.get(hit.chunk_id)
        if row is None:
            continue
        chunk, version, doc, cat = row
        if chunk.version_id not in allowed_set:  # never trust the index alone
            continue
        results.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                score=hit.score,
                text=chunk.text,
                page=chunk.page,
                section=chunk.section,
                document_id=doc.id,
                document_title=doc.title,
                version_number=version.version_number,
                category=cat.name,
            )
        )
    return results
