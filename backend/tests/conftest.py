import os

# Settings must exist before the app module is imported.
os.environ.setdefault("NORA_SECRET_KEY", "test-secret-key-that-is-long-enough-000000")
os.environ.setdefault("NORA_ENVIRONMENT", "test")

from dataclasses import dataclass  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from qdrant_client import QdrantClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.db import Base  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import build_services, create_app  # noqa: E402
from app.models import Category, Department, Role, User  # noqa: E402
from app.services import Services  # noqa: E402
from tests.fakes import KeywordEmbedder, ScriptedLLM  # noqa: E402

PASSWORD = "correct-horse-battery"


@dataclass
class World:
    """Everything a test needs: the app client, the services and handy ids."""

    client: TestClient
    services: Services
    llm: ScriptedLLM
    categories: dict[str, str]
    departments: dict[str, str]

    def login(self, email: str) -> None:
        self.client.cookies.clear()
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text

    def create_document(
        self,
        title: str,
        text: str,
        departments: list[str] | None = None,
        publish: bool = True,
        category: str = "politicas",
    ) -> str:
        """Create, upload, index and (optionally) publish a document as HR."""
        self.login("rh@test.example")
        r = self.client.post(
            "/api/v1/documents",
            json={
                "title": title,
                "category_id": self.categories[category],
                "department_ids": [self.departments[d] for d in departments or []],
            },
        )
        assert r.status_code == 201, r.text
        doc_id = r.json()["id"]
        self.upload(doc_id, text)
        if publish:
            r = self.client.post(f"/api/v1/documents/{doc_id}/publish")
            assert r.status_code == 200, r.text
        return doc_id

    def upload(self, doc_id: str, text: str | bytes, filename: str = "doc.md"):
        data = text.encode() if isinstance(text, str) else text
        return self.client.post(
            f"/api/v1/documents/{doc_id}/versions", files={"file": (filename, data)}
        )

    def ask(self, question: str, conversation_id: str | None = None) -> dict:
        r = self.client.post(
            "/api/v1/chat", json={"message": question, "conversation_id": conversation_id}
        )
        assert r.status_code == 200, r.text
        return r.json()


@pytest.fixture
def world(tmp_path) -> World:
    settings = Settings(
        environment="test",
        secret_key="test-secret-key-that-is-long-enough-000000",
        database_url="sqlite://",
        files_dir=str(tmp_path / "files"),
        min_relevance=0.2,
        chunk_size_words=60,
        chunk_overlap_words=10,
    )
    llm = ScriptedLLM()
    services = build_services(
        settings, embedder=KeywordEmbedder(), llm=llm, qdrant=QdrantClient(":memory:")
    )
    engine = services.session_factory.kw["bind"]
    Base.metadata.create_all(engine)

    with services.session_factory() as db:
        departments = {n: Department(name=n) for n in ("RH", "Engenharia", "Diretoria")}
        categories = {"politicas": Category(name="Políticas internas", slug="politicas")}
        db.add_all([*departments.values(), *categories.values()])
        db.flush()
        db.add_all(
            [
                User(
                    name="Rita RH",
                    email="rh@test.example",
                    password_hash=hash_password(PASSWORD),
                    role=Role.ADMIN,
                    department_id=departments["RH"].id,
                ),
                User(
                    name="Bruno Dev",
                    email="bruno@test.example",
                    password_hash=hash_password(PASSWORD),
                    department_id=departments["Engenharia"].id,
                ),
                User(
                    name="Diana Diretora",
                    email="diana@test.example",
                    password_hash=hash_password(PASSWORD),
                    department_id=departments["Diretoria"].id,
                ),
                User(
                    name="Ex Colaborador",
                    email="ex@test.example",
                    password_hash=hash_password(PASSWORD),
                    is_active=False,
                ),
            ]
        )
        db.commit()
        dep_ids = {k: v.id for k, v in departments.items()}
        cat_ids = {k: v.id for k, v in categories.items()}

    with TestClient(create_app(services)) as client:
        yield World(client, services, llm, cat_ids, dep_ids)
