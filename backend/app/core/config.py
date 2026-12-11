"""Application settings, read from environment variables (or a .env file).

Every tunable value lives here, so the rest of the code never reads os.environ directly.
See ../../.env.example for the documented list.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NORA_",
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"

    # --- Storage -------------------------------------------------------------------------
    # SQLite works out of the box for local development; docker-compose sets Postgres.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'nora.db').as_posix()}"
    # Qdrant: either a server URL (docker-compose) or a local folder (embedded mode).
    qdrant_url: str | None = None
    qdrant_path: str = str(BACKEND_DIR / "data" / "qdrant")
    qdrant_collection: str = "nora_chunks"
    files_dir: str = str(BACKEND_DIR / "data" / "files")
    max_upload_mb: int = 10

    # --- Security ------------------------------------------------------------------------
    # No default on purpose: the app refuses to start without a secret.
    secret_key: str = Field(min_length=32)
    session_hours: int = 8
    cookie_secure: bool = False  # set True behind HTTPS
    # Password for the demo users created by scripts/seed_demo.py (never used in production).
    demo_password: str | None = None
    login_rate_per_minute: int = 10
    chat_rate_per_minute: int = 20

    # --- Embeddings ----------------------------------------------------------------------
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    # Where the embedding model is downloaded (kept between runs; a volume in Docker).
    embedding_cache_dir: str = str(BACKEND_DIR / "data" / "models")

    # --- Generation (LLM) ----------------------------------------------------------------
    # "ollama" = local model; "openai_compatible" = any API that speaks the OpenAI chat format
    # (OpenAI, Groq, OpenRouter, Gemini's OpenAI endpoint...).
    llm_provider: Literal["ollama", "openai_compatible"] = "ollama"
    llm_model: str = "qwen3.5:4b"
    llm_base_url: str = "http://localhost:11434"
    llm_api_key: str | None = None
    llm_temperature: float = 0.1
    # Let reasoning models (e.g. qwen3.x) think before answering. Much slower on CPU.
    llm_think: bool = False
    llm_timeout_seconds: float = 120.0
    # Optional prices (USD per 1M tokens) to estimate cost per query. 0 = free/local.
    llm_input_price_per_mtok: float = 0.0
    llm_output_price_per_mtok: float = 0.0

    # --- RAG -----------------------------------------------------------------------------
    chunk_size_words: int = 180
    chunk_overlap_words: int = 40
    top_k: int = 5
    min_relevance: float = 0.35
    max_question_chars: int = 1000

    # --- Assistant (what HR can customize) -----------------------------------------------
    company_name: str = "Lumi Tecnologia"
    welcome_message: str = "Olá, {name}! Como posso te ajudar hoje?"
    no_answer_message: str = (
        "Não encontrei essa informação nos documentos oficiais disponíveis para você."
    )
    hr_contact: str = "Fale com o RH pelo e-mail rh@lumi.example ou pelo ramal 2020, das 9h às 18h."
    suggested_questions: list[str] = [
        "Posso trabalhar de outro estado por uma semana?",
        "Como solicito reembolso de despesas?",
        "Quantos dias de férias eu tenho?",
    ]

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.environment == "production" and not self.cookie_secure:
            raise ValueError("NORA_COOKIE_SECURE must be true in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
