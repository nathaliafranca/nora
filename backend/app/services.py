"""The app's long-lived services, created once at startup and shared by every request.

Grouping them in one object makes dependencies explicit and lets tests swap any piece
(a fake embedder, a fake LLM, an in-memory database) without touching the code under test.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import RateLimiter
from app.llm.embeddings import Embedder
from app.llm.providers import LLMProvider
from app.rag.vector_store import VectorStore
from app.storage import LocalFileStorage


@dataclass
class Services:
    settings: Settings
    session_factory: sessionmaker[Session]
    embedder: Embedder
    vector_store: VectorStore
    llm: LLMProvider
    storage: LocalFileStorage
    login_limiter: RateLimiter
    chat_limiter: RateLimiter
