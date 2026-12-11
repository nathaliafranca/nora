"""NORA Assistant: ask questions, conversation history and feedback.

Conversations belong to one person. Every query below filters by the current user, so
nobody can read or delete someone else's conversation, not even HR.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models import (
    AnswerStatus,
    Conversation,
    Feedback,
    Message,
    MessageCitation,
    MessageRole,
    User,
    utcnow,
)
from app.rag.engine import answer_question
from app.rag.guardrails import clean_question
from app.schemas import (
    AssistantConfigOut,
    ChatIn,
    ChatOut,
    CitationOut,
    ConversationDetail,
    ConversationOut,
    FeedbackIn,
    MessageOut,
)
from app.services import Services

router = APIRouter(prefix="/api/v1", tags=["assistant"])

EXCERPT_CHARS = 400


def citation_out(citation: MessageCitation) -> CitationOut:
    chunk = citation.chunk
    version = chunk.version
    text = chunk.text
    return CitationOut(
        label=citation.label,
        document_id=version.document_id,
        document_title=version.document.title,
        version_number=version.version_number,
        page=chunk.page,
        section=chunk.section,
        excerpt=text
        if len(text) <= EXCERPT_CHARS
        else text[:EXCERPT_CHARS].rsplit(" ", 1)[0] + "…",
    )


def _hr_contact(services: Services, message: Message) -> str | None:
    if message.role == MessageRole.ASSISTANT and message.status != AnswerStatus.ANSWERED:
        return services.settings.hr_contact
    return None


def _own_conversation(db: Session, user: User, conversation_id: str) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversa não encontrada")
    return conversation


@router.get("/assistant/config", response_model=AssistantConfigOut)
def assistant_config(request: Request, user: User = Depends(get_current_user)):
    s = request.app.state.services.settings
    first_name = user.name.split()[0] if user.name else ""
    return AssistantConfigOut(
        company_name=s.company_name,
        welcome_message=s.welcome_message.replace("{name}", first_name),
        suggested_questions=s.suggested_questions,
        hr_contact=s.hr_contact,
    )


@router.post("/chat", response_model=ChatOut)
def chat(
    body: ChatIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    services: Services = request.app.state.services
    if not services.chat_limiter.allow(user.id):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas perguntas seguidas.")
    try:
        question = clean_question(body.message, services.settings.max_question_chars)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    if body.conversation_id:
        conversation = _own_conversation(db, user, body.conversation_id)
    else:
        title = question if len(question) <= 80 else question[:80].rsplit(" ", 1)[0] + "…"
        conversation = Conversation(user_id=user.id, title=title)
        db.add(conversation)
        db.flush()

    db.add(Message(conversation_id=conversation.id, role=MessageRole.USER, content=question))
    result = answer_question(services, db, user, question)
    db.flush()  # give the execution its id

    reply = Message(
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=result.answer,
        status=result.status,
        execution_id=result.execution.id if result.execution else None,
    )
    reply.citations = [
        MessageCitation(chunk_id=c.chunk.chunk_id, label=c.label) for c in result.citations
    ]
    db.add(reply)
    conversation.updated_at = utcnow()
    db.commit()
    db.refresh(reply)

    return ChatOut(
        conversation_id=conversation.id,
        message_id=reply.id,
        status=reply.status,
        answer=reply.content,
        citations=[citation_out(c) for c in reply.citations],
        hr_contact=services.settings.hr_contact if result.show_hr_contact else None,
    )


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
    ).all()


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    services: Services = request.app.state.services
    conversation = _own_conversation(db, user, conversation_id)
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[
            MessageOut(
                id=m.id,
                role=m.role,
                content=m.content,
                status=m.status,
                citations=[citation_out(c) for c in m.citations],
                rating=m.feedback.rating if m.feedback else None,
                hr_contact=_hr_contact(services, m),
                created_at=m.created_at,
            )
            for m in conversation.messages
        ],
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Delete for real (messages, citations, feedback): the person's data, the person's call."""
    conversation = _own_conversation(db, user, conversation_id)
    db.delete(conversation)
    db.commit()


@router.post("/messages/{message_id}/feedback", status_code=status.HTTP_204_NO_CONTENT)
def give_feedback(
    message_id: str,
    body: FeedbackIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    message = db.get(Message, message_id)
    if (
        message is None
        or message.role != MessageRole.ASSISTANT
        or message.conversation.user_id != user.id
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mensagem não encontrada")
    if message.feedback:
        message.feedback.rating = body.rating
        message.feedback.comment = body.comment
    else:
        message.feedback = Feedback(user_id=user.id, rating=body.rating, comment=body.comment)
    db.commit()
