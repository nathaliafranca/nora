"""NORA Workspace (HR): metrics, AI review (curation) and the technical execution log.

Privacy by design: metrics are aggregated, and the review queue shows the question and the
answer but never who asked. HR improves the knowledge base, not monitors people.
"""

from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.chat import citation_out
from app.core.db import get_db
from app.core.deps import require_admin
from app.models import (
    AnswerStatus,
    Chunk,
    Conversation,
    Document,
    Execution,
    Feedback,
    IndexingStatus,
    Message,
    MessageCitation,
    MessageRole,
    PublicationStatus,
    Rating,
    ReviewItem,
    ReviewStatus,
    User,
    utcnow,
)
from app.schemas import (
    DailyCount,
    ExecutionOut,
    MetricsOut,
    ReviewEntry,
    ReviewUpdate,
    TopicCount,
)

router = APIRouter(
    prefix="/api/v1/admin", tags=["workspace (HR)"], dependencies=[Depends(require_admin)]
)


@router.get("/metrics", response_model=MetricsOut)
def metrics(db: Session = Depends(get_db)):
    since = utcnow() - timedelta(days=30)

    status_counts = Counter(
        db.scalars(select(Message.status).where(Message.role == MessageRole.ASSISTANT)).all()
    )
    ratings = Counter(db.scalars(select(Feedback.rating)).all())
    rated = ratings[Rating.UP] + ratings[Rating.DOWN]

    active_users = db.scalar(
        select(func.count(func.distinct(Conversation.user_id)))
        .join(Message, Message.conversation_id == Conversation.id)
        .where(Message.created_at >= since)
    )

    latencies = sorted(db.scalars(select(Execution.total_ms)).all())
    avg = round(sum(latencies) / len(latencies), 1) if latencies else None
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else None

    documents = db.scalars(select(Document)).all()
    with_errors = sum(
        1
        for d in documents
        if d.versions and d.versions[-1].indexing_status == IndexingStatus.ERROR
    )

    # Which documents and categories answers relied on (one count per answer).
    cited = db.execute(select(MessageCitation.message_id, MessageCitation.chunk_id)).all()
    doc_counter: Counter[str] = Counter()
    cat_counter: Counter[str] = Counter()
    seen: set[tuple[str, str]] = set()
    if cited:
        chunk_docs = {
            c.id: c.version.document
            for c in db.scalars(select(Chunk).where(Chunk.id.in_({c for _, c in cited}))).all()
        }
        for message_id, chunk_id in cited:
            doc = chunk_docs.get(chunk_id)
            if doc is None or (message_id, doc.id) in seen:
                continue
            seen.add((message_id, doc.id))
            doc_counter[doc.title] += 1
            cat_counter[doc.category.name] += 1

    per_day: Counter[str] = Counter(
        m.date().isoformat()
        for m in db.scalars(
            select(Message.created_at).where(
                Message.role == MessageRole.USER, Message.created_at >= since
            )
        ).all()
    )

    return MetricsOut(
        total_employees=db.scalar(select(func.count()).select_from(User).where(User.is_active))
        or 0,
        active_users_30d=active_users or 0,
        total_questions=sum(status_counts.values()),
        answered=status_counts[AnswerStatus.ANSWERED],
        abstained=status_counts[AnswerStatus.ABSTAINED],
        errors=status_counts[AnswerStatus.ERROR],
        satisfaction_rate=round(ratings[Rating.UP] / rated, 3) if rated else None,
        feedback_count=rated,
        documents_published=sum(
            1 for d in documents if d.publication_status == PublicationStatus.PUBLISHED
        ),
        documents_with_errors=with_errors,
        avg_latency_ms=avg,
        p95_latency_ms=p95,
        top_categories=[TopicCount(name=n, count=c) for n, c in cat_counter.most_common(5)],
        top_documents=[TopicCount(name=n, count=c) for n, c in doc_counter.most_common(5)],
        questions_per_day=[DailyCount(day=d, count=c) for d, c in sorted(per_day.items())],
    )


@router.get("/review", response_model=list[ReviewEntry])
def review_queue(
    db: Session = Depends(get_db),
    review_status: ReviewStatus = ReviewStatus.OPEN,
    limit: int = Query(default=100, le=500),
):
    """Answers that need attention: no answer, technical error, or a thumbs-down."""
    messages = db.scalars(
        select(Message)
        .outerjoin(Feedback, Feedback.message_id == Message.id)
        .outerjoin(ReviewItem, ReviewItem.message_id == Message.id)
        .where(
            Message.role == MessageRole.ASSISTANT,
            or_(
                Message.status.in_([AnswerStatus.ABSTAINED, AnswerStatus.ERROR]),
                Feedback.rating == Rating.DOWN,
            ),
            or_(ReviewItem.status == review_status, ReviewItem.id.is_(None))
            if review_status == ReviewStatus.OPEN
            else ReviewItem.status == review_status,
        )
        .order_by(Message.created_at.desc())
        .limit(limit)
    ).all()

    entries = []
    for m in messages:
        history = m.conversation.messages
        index = history.index(m)
        question = next(
            (h.content for h in reversed(history[:index]) if h.role == MessageRole.USER), ""
        )
        review = m.review
        entries.append(
            ReviewEntry(
                message_id=m.id,
                question=question,
                answer=m.content,
                status=m.status,
                rating=m.feedback.rating if m.feedback else None,
                feedback_comment=m.feedback.comment if m.feedback else None,
                citations=[citation_out(c) for c in m.citations],
                created_at=m.created_at,
                classification=review.classification if review else None,
                curator_notes=review.curator_notes if review else None,
                review_status=review.status if review else ReviewStatus.OPEN,
            )
        )
    return entries


@router.patch("/review/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_review(message_id: str, body: ReviewUpdate, db: Session = Depends(get_db)):
    message = db.get(Message, message_id)
    if message is None or message.role != MessageRole.ASSISTANT:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mensagem não encontrada")
    review = message.review or ReviewItem(message_id=message.id)
    if body.classification is not None:
        review.classification = body.classification
    if body.curator_notes is not None:
        review.curator_notes = body.curator_notes
    if body.status is not None:
        review.status = body.status
    message.review = review
    db.commit()


@router.get("/executions", response_model=list[ExecutionOut])
def executions(db: Session = Depends(get_db), limit: int = Query(default=100, le=500)):
    return db.scalars(select(Execution).order_by(Execution.created_at.desc()).limit(limit)).all()
