"""API contracts (Pydantic). They validate everything that comes in and shape what goes out.

Outgoing schemas list fields explicitly, so internal data (password hashes, file paths) can
never leak by accident.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import (
    AnswerStatus,
    DocumentKind,
    IndexingStatus,
    MessageRole,
    PublicationStatus,
    Rating,
    ReviewClassification,
    ReviewStatus,
    Role,
)


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth ----------------------------------------------------------------------------------
class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class DepartmentOut(_Out):
    id: str
    name: str


class UserOut(_Out):
    id: str
    name: str
    email: str
    role: Role
    job_title: str | None
    department: DepartmentOut | None


# --- Knowledge base ------------------------------------------------------------------------
class CategoryOut(_Out):
    id: str
    name: str
    slug: str


class DocumentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    category_id: str
    kind: DocumentKind = DocumentKind.FILE
    department_ids: list[str] = Field(
        default_factory=list, description="Empty = visible to everyone"
    )


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    category_id: str | None = None
    department_ids: list[str] | None = None


class VersionOut(_Out):
    id: str
    version_number: int
    original_filename: str
    mime_type: str
    indexing_status: IndexingStatus
    error_message: str | None
    chunk_count: int
    created_at: datetime
    indexed_at: datetime | None
    is_active: bool = False


class DocumentOut(BaseModel):
    id: str
    title: str
    description: str | None
    kind: DocumentKind
    category: CategoryOut
    owner_name: str
    publication_status: PublicationStatus
    active_version: VersionOut | None
    latest_version: VersionOut | None
    departments: list[DepartmentOut]
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentDetail(DocumentOut):
    versions: list[VersionOut]


class DocumentContent(BaseModel):
    document_id: str
    title: str
    version_number: int
    text: str


# --- Chat ----------------------------------------------------------------------------------
class ChatIn(BaseModel):
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=5000)


class CitationOut(BaseModel):
    label: int
    document_id: str
    document_title: str
    version_number: int
    page: int | None
    section: str | None
    excerpt: str


class ChatOut(BaseModel):
    conversation_id: str
    message_id: str
    status: AnswerStatus
    answer: str
    citations: list[CitationOut]
    hr_contact: str | None


class ConversationOut(_Out):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    id: str
    role: MessageRole
    content: str
    status: AnswerStatus | None
    citations: list[CitationOut]
    rating: Rating | None
    hr_contact: str | None
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class FeedbackIn(BaseModel):
    rating: Rating
    comment: str | None = Field(default=None, max_length=1000)


class AssistantConfigOut(BaseModel):
    company_name: str
    welcome_message: str
    suggested_questions: list[str]
    hr_contact: str


# --- Admin ---------------------------------------------------------------------------------
class TopicCount(BaseModel):
    name: str
    count: int


class DailyCount(BaseModel):
    day: str
    count: int


class MetricsOut(BaseModel):
    total_employees: int
    active_users_30d: int
    total_questions: int
    answered: int
    abstained: int
    errors: int
    satisfaction_rate: float | None
    feedback_count: int
    documents_published: int
    documents_with_errors: int
    avg_latency_ms: float | None
    p95_latency_ms: float | None
    top_categories: list[TopicCount]
    top_documents: list[TopicCount]
    questions_per_day: list[DailyCount]


class ReviewEntry(BaseModel):
    message_id: str
    question: str
    answer: str
    status: AnswerStatus
    rating: Rating | None
    feedback_comment: str | None
    citations: list[CitationOut]
    created_at: datetime
    classification: ReviewClassification | None
    curator_notes: str | None
    review_status: ReviewStatus


class ReviewUpdate(BaseModel):
    classification: ReviewClassification | None = None
    curator_notes: str | None = Field(default=None, max_length=2000)
    status: ReviewStatus | None = None


class ExecutionOut(_Out):
    id: str
    request_id: str
    created_at: datetime
    llm_provider: str
    llm_model: str
    embedding_model: str
    status: AnswerStatus
    retrieval_ms: float
    generation_ms: float
    total_ms: float
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: float | None
    retrieved: list
    suspected_injection: bool
    error: str | None
