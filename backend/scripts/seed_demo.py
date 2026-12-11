"""Create the demo company: database schema, departments, users, categories and documents.

    uv run python -m scripts.seed_demo            # first time
    uv run python -m scripts.seed_demo --reset    # wipe everything and start over

Documents are indexed for real (extraction, chunking, embeddings, Qdrant), version by
version, exactly like an HR upload. Stop the API first when using the embedded Qdrant
(local folder): only one process can open it at a time.

Demo passwords come from NORA_DEMO_PASSWORD. This script refuses to run in production.
"""

import argparse
import hashlib
import sys

import yaml
from alembic.config import Config
from qdrant_client import QdrantClient
from sqlalchemy import inspect, select, text

from alembic import command
from app.core.config import BACKEND_DIR, get_settings
from app.core.db import Base, make_engine
from app.core.security import hash_password
from app.ingestion.extract import detect_mime_type
from app.ingestion.pipeline import process_version
from app.main import build_services
from app.models import (
    Category,
    Department,
    Document,
    DocumentKind,
    DocumentVersion,
    IndexingStatus,
    PublicationStatus,
    Role,
    User,
    utcnow,
)

DEMO_DIR = BACKEND_DIR.parent / "demo-data"
EXTENSIONS = {"text/markdown": ".md", "text/plain": ".txt"}


def migrate() -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(config, "head")


def reset(settings) -> None:
    engine = make_engine(settings.database_url)
    import app.models  # noqa: F401 - register tables

    # documents <-> document_versions point at each other: break the cycle before dropping.
    with engine.begin() as conn:
        if inspect(engine).has_table("documents"):
            conn.execute(text("UPDATE documents SET active_version_id = NULL"))
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    engine.dispose()
    client = (
        QdrantClient(url=settings.qdrant_url)
        if settings.qdrant_url
        else QdrantClient(path=settings.qdrant_path)
    )
    if client.collection_exists(settings.qdrant_collection):
        client.delete_collection(settings.qdrant_collection)
    client.close()
    print("Reset done.")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # accents on the Windows console
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="wipe data before seeding")
    args = parser.parse_args()

    settings = get_settings()
    if settings.environment == "production":
        print("Refusing to seed demo data in production.")
        return 1
    password = settings.demo_password
    if not password or len(password) < 8:
        print("Set NORA_DEMO_PASSWORD (8+ characters) with the password for demo users.")
        return 1

    if args.reset:
        reset(settings)
    migrate()

    manifest = yaml.safe_load((DEMO_DIR / "manifest.yaml").read_text(encoding="utf-8"))
    services = build_services(settings)

    with services.session_factory() as db:
        if db.scalar(select(User).limit(1)) is not None:
            print("Database already has data. Use --reset to start over.")
            return 1

        departments = {name: Department(name=name) for name in manifest["departments"]}
        db.add_all(departments.values())
        categories = {
            c["slug"]: Category(name=c["name"], slug=c["slug"]) for c in manifest["categories"]
        }
        db.add_all(categories.values())
        users = {}
        for u in manifest["users"]:
            users[u["email"]] = User(
                name=u["name"],
                email=u["email"],
                password_hash=hash_password(password),
                role=Role(u["role"]),
                job_title=u.get("job_title"),
                department=departments[u["department"]],
            )
        db.add_all(users.values())
        db.commit()
        admin = next(u for u in users.values() if u.role == Role.ADMIN)

        for spec in manifest["documents"]:
            doc = Document(
                title=spec["title"],
                description=spec.get("description"),
                kind=DocumentKind(spec.get("kind", "file")),
                category=categories[spec["category"]],
                owner=admin,
                allowed_departments=[departments[d] for d in spec.get("departments", [])],
            )
            db.add(doc)
            db.commit()
            for number, relative in enumerate(spec["versions"], start=1):
                path = DEMO_DIR / relative
                data = path.read_bytes()
                mime = detect_mime_type(data, path.name)
                version = DocumentVersion(
                    document_id=doc.id,
                    version_number=number,
                    original_filename=path.name,
                    file_path=services.storage.save(data, EXTENSIONS[mime]),
                    sha256=hashlib.sha256(data).hexdigest(),
                    mime_type=mime,
                    created_by=admin.id,
                )
                db.add(version)
                db.commit()
                process_version(services, version.id)
                db.refresh(version)
                state = version.indexing_status.value
                print(f"  {doc.title} v{number}: {state} ({version.chunk_count} chunks)")
                if version.indexing_status != IndexingStatus.INDEXED:
                    print(f"    error: {version.error_message}")
            db.refresh(doc)
            if spec.get("publish", True) and doc.active_version_id:
                doc.publication_status = PublicationStatus.PUBLISHED
                doc.published_at = utcnow()
                db.commit()

    print("\nDemo users (password = NORA_DEMO_PASSWORD):")
    for u in manifest["users"]:
        print(f"  {u['role']:<9} {u['email']:<24} {u['name']} — {u['department']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
