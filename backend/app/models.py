"""Database tables (SQLAlchemy ORM models).

Postgres (or SQLite locally) is the source of truth: it decides which document version is
active, published and visible to whom. Qdrant only stores vectors (see app/rag/vector_store.py).
"""

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import (
    DateTime as SADateTime,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


def DateTime():  # noqa: N802 - small helper so every timestamp is timezone-aware
    return SADateTime(timezone=True)


class Role(enum.StrEnum):
    ADMIN = "admin"  # HR team (NORA Workspace)
    EMPLOYEE = "employee"  # everyone else (NORA Assistant)


class DocumentKind(enum.StrEnum):
    FILE = "file"
    ARTICLE = "article"


class PublicationStatus(enum.StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class IndexingStatus(enum.StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    ERROR = "error"


class AnswerStatus(enum.StrEnum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"  # not enough information in the documents
    ERROR = "error"


class MessageRole(enum.StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class Rating(enum.StrEnum):
    UP = "up"
    DOWN = "down"


class ReviewClassification(enum.StrEnum):
    MISSING_INFO = "missing_info"
    OUTDATED_INFO = "outdated_info"
    WRONG_ANSWER = "wrong_answer"
    RETRIEVAL_PROBLEM = "retrieval_problem"
    INCOMPLETE_ANSWER = "incomplete_answer"
    INTERPRETATION_PROBLEM = "interpretation_problem"
    TECHNICAL_FAILURE = "technical_failure"


class ReviewStatus(enum.StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"


def _enum(e: type[enum.Enum]) -> Enum:
    # Store enum values as plain strings: portable between SQLite and Postgres.
    return Enum(e, native_enum=False, length=32, values_callable=lambda x: [m.value for m in x])


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role), default=Role.EMPLOYEE)
    job_title: Mapped[str | None] = mapped_column(String(120))
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow)

    department: Mapped[Department | None] = relationship()


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[DocumentKind] = mapped_column(_enum(DocumentKind), default=DocumentKind.FILE)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"))
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    publication_status: Mapped[PublicationStatus] = mapped_column(
        _enum(PublicationStatus), default=PublicationStatus.DRAFT
    )
    # The only version used to answer questions. Changes in one transaction (see ingestion).
    active_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("document_versions.id", use_alter=True, name="fk_documents_active_version")
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime())
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow, onupdate=utcnow)

    category: Mapped[Category] = relationship()
    owner: Mapped[User] = relationship()
    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document",
        foreign_keys="DocumentVersion.document_id",
        order_by="DocumentVersion.version_number",
    )
    active_version: Mapped["DocumentVersion | None"] = relationship(
        foreign_keys=[active_version_id], post_update=True
    )
    # No rows here = visible to everyone. Rows = visible only to these departments.
    allowed_departments: Mapped[list[Department]] = relationship(secondary="document_access")


class DocumentAccess(Base):
    __tablename__ = "document_access"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version_number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    version_number: Mapped[int] = mapped_column(Integer)
    original_filename: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(500))  # generated name, never the original
    sha256: Mapped[str] = mapped_column(String(64))
    mime_type: Mapped[str] = mapped_column(String(100))
    indexing_status: Mapped[IndexingStatus] = mapped_column(
        _enum(IndexingStatus), default=IndexingStatus.PENDING
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime())

    document: Mapped[Document] = relationship(back_populates="versions", foreign_keys=[document_id])


class Chunk(Base):
    """A piece of a document version. Its id is also the point id in Qdrant."""

    __tablename__ = "chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    version_id: Mapped[str] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    page: Mapped[int | None] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(300))
    word_count: Mapped[int] = mapped_column(Integer)

    version: Mapped[DocumentVersion] = relationship()


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow, onupdate=utcnow)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        # Tie-break: a question and its answer may share a timestamp; "user" sorts first.
        order_by=lambda: [Message.created_at, Message.role.desc()],
    )


class Execution(Base):
    """Technical record of one RAG run (LLMOps). Holds no question or answer text."""

    __tablename__ = "executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    request_id: Mapped[str] = mapped_column(String(36), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow, index=True)
    llm_provider: Mapped[str] = mapped_column(String(40))
    llm_model: Mapped[str] = mapped_column(String(120))
    embedding_model: Mapped[str] = mapped_column(String(200))
    status: Mapped[AnswerStatus] = mapped_column(_enum(AnswerStatus))
    retrieval_ms: Mapped[float] = mapped_column(Float, default=0)
    generation_ms: Mapped[float] = mapped_column(Float, default=0)
    total_ms: Mapped[float] = mapped_column(Float, default=0)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float)
    # [{"chunk_id": ..., "document_id": ..., "score": ...}]
    retrieved: Mapped[list] = mapped_column(JSON, default=list)
    suspected_injection: Mapped[bool] = mapped_column(default=False)
    error: Mapped[str | None] = mapped_column(Text)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[MessageRole] = mapped_column(_enum(MessageRole))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[AnswerStatus | None] = mapped_column(_enum(AnswerStatus))
    execution_id: Mapped[str | None] = mapped_column(ForeignKey("executions.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    citations: Mapped[list["MessageCitation"]] = relationship(
        cascade="all, delete-orphan", order_by="MessageCitation.label"
    )
    feedback: Mapped["Feedback | None"] = relationship(cascade="all, delete-orphan", uselist=False)
    review: Mapped["ReviewItem | None"] = relationship(cascade="all, delete-orphan", uselist=False)


class MessageCitation(Base):
    __tablename__ = "message_citations"

    message_id: Mapped[str] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    chunk_id: Mapped[str] = mapped_column(ForeignKey("chunks.id"), primary_key=True)
    label: Mapped[int] = mapped_column(Integer)

    chunk: Mapped[Chunk] = relationship()


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    message_id: Mapped[str] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), unique=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[Rating] = mapped_column(_enum(Rating))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow)


class ReviewItem(Base):
    """HR curation notes about one assistant answer."""

    __tablename__ = "review_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    message_id: Mapped[str] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), unique=True
    )
    classification: Mapped[ReviewClassification | None] = mapped_column(_enum(ReviewClassification))
    curator_notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ReviewStatus] = mapped_column(_enum(ReviewStatus), default=ReviewStatus.OPEN)
    updated_at: Mapped[datetime] = mapped_column(DateTime(), default=utcnow, onupdate=utcnow)
