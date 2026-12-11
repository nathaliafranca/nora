"""Knowledge base: documents, versions, publishing (HR) and browsing (everyone).

HR (admin) sees and manages every document. Employees only see published documents they
are allowed to read, and only their active version.
"""

import hashlib
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user, require_admin
from app.ingestion.chunking import normalize
from app.ingestion.extract import (
    MARKDOWN,
    UnsupportedFileError,
    detect_mime_type,
    extract_blocks,
)
from app.ingestion.pipeline import process_version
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
from app.rag.retrieval import allowed_version_ids
from app.schemas import (
    CategoryOut,
    DepartmentOut,
    DocumentContent,
    DocumentCreate,
    DocumentDetail,
    DocumentOut,
    DocumentUpdate,
    VersionOut,
)
from app.services import Services

router = APIRouter(prefix="/api/v1", tags=["knowledge base"])

_EXTENSIONS = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "text/markdown": ".md",
    "text/plain": ".txt",
}


# --- Helpers -------------------------------------------------------------------------------
def _version_out(version: DocumentVersion, active_id: str | None) -> VersionOut:
    out = VersionOut.model_validate(version)
    out.is_active = version.id == active_id
    return out


def _document_out(doc: Document, detail: bool = False) -> DocumentOut | DocumentDetail:
    latest = doc.versions[-1] if doc.versions else None
    data = {
        "id": doc.id,
        "title": doc.title,
        "description": doc.description,
        "kind": doc.kind,
        "category": CategoryOut.model_validate(doc.category),
        "owner_name": doc.owner.name,
        "publication_status": doc.publication_status,
        "active_version": _version_out(doc.active_version, doc.active_version_id)
        if doc.active_version
        else None,
        "latest_version": _version_out(latest, doc.active_version_id) if latest else None,
        "departments": [DepartmentOut.model_validate(d) for d in doc.allowed_departments],
        "published_at": doc.published_at,
        "created_at": doc.created_at,
        "updated_at": doc.updated_at,
    }
    if detail:
        data["versions"] = [_version_out(v, doc.active_version_id) for v in doc.versions]
        return DocumentDetail(**data)
    return DocumentOut(**data)


def _get_document(db: Session, document_id: str) -> Document:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento não encontrado")
    return doc


def _readable_document(db: Session, user: User, document_id: str) -> Document:
    """Return the document if this user may read it; 404 otherwise (do not reveal it exists)."""
    doc = _get_document(db, document_id)
    if user.role == Role.ADMIN:
        return doc
    if doc.active_version_id and doc.active_version_id in allowed_version_ids(db, user):
        return doc
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento não encontrado")


def _departments(db: Session, ids: list[str]) -> list[Department]:
    found = db.scalars(select(Department).where(Department.id.in_(ids))).all() if ids else []
    if len(found) != len(set(ids)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Departamento inválido")
    return list(found)


def _services(request: Request) -> Services:
    return request.app.state.services


# --- Reference data ------------------------------------------------------------------------
@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.scalars(select(Category).order_by(Category.name)).all()


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return db.scalars(select(Department).order_by(Department.name)).all()


# --- Documents -----------------------------------------------------------------------------
@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    category_id: str | None = None,
    publication_status: PublicationStatus | None = None,
    q: str | None = Query(default=None, max_length=100),
):
    query = select(Document).order_by(Document.updated_at.desc())
    if user.role != Role.ADMIN:
        allowed = allowed_version_ids(db, user)
        query = query.where(Document.active_version_id.in_(allowed))
    elif publication_status:
        query = query.where(Document.publication_status == publication_status)
    if category_id:
        query = query.where(Document.category_id == category_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Document.title.ilike(like), Document.description.ilike(like)))
    return [_document_out(d) for d in db.scalars(query).all()]


@router.post("/documents", response_model=DocumentDetail, status_code=status.HTTP_201_CREATED)
def create_document(
    body: DocumentCreate, db: Session = Depends(get_db), user: User = Depends(require_admin)
):
    if db.get(Category, body.category_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Categoria inválida")
    doc = Document(
        title=body.title.strip(),
        description=body.description,
        category_id=body.category_id,
        kind=body.kind,
        owner_id=user.id,
    )
    doc.allowed_departments = _departments(db, body.department_ids)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _document_out(doc, detail=True)


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    doc = _readable_document(db, user, document_id)
    out = _document_out(doc, detail=True)
    if user.role != Role.ADMIN:
        # Employees see only the version in use, not drafts or failed uploads.
        out.versions = [v for v in out.versions if v.is_active]
        out.latest_version = out.active_version
    return out


@router.patch("/documents/{document_id}", response_model=DocumentDetail)
def update_document(
    document_id: str,
    body: DocumentUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    doc = _get_document(db, document_id)
    if body.title is not None:
        doc.title = body.title.strip()
    if body.description is not None:
        doc.description = body.description
    if body.category_id is not None:
        if db.get(Category, body.category_id) is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Categoria inválida")
        doc.category_id = body.category_id
    if body.department_ids is not None:
        doc.allowed_departments = _departments(db, body.department_ids)
    doc.updated_at = utcnow()
    db.commit()
    return _document_out(doc, detail=True)


@router.post(
    "/documents/{document_id}/versions",
    response_model=DocumentDetail,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_version(
    document_id: str,
    request: Request,
    background: BackgroundTasks,
    file: UploadFile | None = File(default=None),
    content: str | None = Form(default=None, max_length=200_000),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Add a new version (a file, or Markdown text for articles) and index it in the background.

    The current active version keeps answering until the new one is indexed successfully.
    """
    services = _services(request)
    doc = _get_document(db, document_id)
    max_bytes = services.settings.max_upload_mb * 1024 * 1024

    if doc.kind == DocumentKind.ARTICLE:
        if not content or not content.strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "O artigo está vazio")
        data = content.encode("utf-8")
        filename, mime = f"{doc.title}.md", MARKDOWN
    else:
        if file is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Envie um arquivo")
        data = await file.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                f"Arquivo maior que {services.settings.max_upload_mb} MB",
            )
        filename = Path(file.filename or "arquivo").name[:255]
        try:
            mime = detect_mime_type(data, filename)
        except UnsupportedFileError as exc:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from exc

    if not data.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Arquivo vazio")

    stored = services.storage.save(data, _EXTENSIONS[mime])
    next_number = (doc.versions[-1].version_number + 1) if doc.versions else 1
    version = DocumentVersion(
        document_id=doc.id,
        version_number=next_number,
        original_filename=filename,
        file_path=stored,
        sha256=hashlib.sha256(data).hexdigest(),
        mime_type=mime,
        created_by=user.id,
    )
    db.add(version)
    doc.updated_at = utcnow()
    db.commit()
    background.add_task(process_version, services, version.id)
    db.refresh(doc)
    return _document_out(doc, detail=True)


@router.post(
    "/documents/{document_id}/reindex",
    response_model=DocumentDetail,
    status_code=status.HTTP_202_ACCEPTED,
)
def reindex(
    document_id: str,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Process the latest file again, as a new version (same file, new embeddings).

    Useful after a technical failure or after changing the chunking/embedding settings.
    """
    services = _services(request)
    doc = _get_document(db, document_id)
    if not doc.versions:
        raise HTTPException(status.HTTP_409_CONFLICT, "O documento ainda não tem arquivo")
    if any(
        v.indexing_status in (IndexingStatus.PENDING, IndexingStatus.PROCESSING)
        for v in doc.versions
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe uma versão em processamento")
    source = doc.versions[-1]
    version = DocumentVersion(
        document_id=doc.id,
        version_number=source.version_number + 1,
        original_filename=source.original_filename,
        file_path=source.file_path,
        sha256=source.sha256,
        mime_type=source.mime_type,
        created_by=user.id,
    )
    db.add(version)
    doc.updated_at = utcnow()
    db.commit()
    background.add_task(process_version, services, version.id)
    db.refresh(doc)
    return _document_out(doc, detail=True)


@router.post("/documents/{document_id}/publish", response_model=DocumentDetail)
def publish(document_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    doc = _get_document(db, document_id)
    if doc.active_version_id is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Só é possível publicar depois que uma versão for indexada"
        )
    doc.publication_status = PublicationStatus.PUBLISHED
    doc.published_at = doc.published_at or utcnow()
    doc.updated_at = utcnow()
    db.commit()
    return _document_out(doc, detail=True)


@router.post("/documents/{document_id}/unpublish", response_model=DocumentDetail)
def unpublish(document_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    doc = _get_document(db, document_id)
    doc.publication_status = PublicationStatus.DRAFT
    doc.updated_at = utcnow()
    db.commit()
    return _document_out(doc, detail=True)


@router.delete("/documents/{document_id}", response_model=DocumentDetail)
def archive(document_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """Archive instead of deleting: old answers keep their citations and history."""
    doc = _get_document(db, document_id)
    doc.publication_status = PublicationStatus.ARCHIVED
    doc.updated_at = utcnow()
    db.commit()
    return _document_out(doc, detail=True)


@router.get("/documents/{document_id}/content", response_model=DocumentContent)
def document_content(
    document_id: str,
    request: Request,
    version_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Readable text of a version (the active one by default; HR may ask for any)."""
    doc = _readable_document(db, user, document_id)
    target_id = version_id if (version_id and user.role == Role.ADMIN) else doc.active_version_id
    version = db.get(DocumentVersion, target_id) if target_id else None
    if version is None or version.document_id != doc.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Versão não encontrada")
    data = _services(request).storage.read(version.file_path)
    parts = []
    for block in extract_blocks(data, version.mime_type):
        text = normalize(block.text)
        if not text:
            continue
        if block.page:
            parts.append(f"--- Página {block.page} ---")
        parts.append(text)
    return DocumentContent(
        document_id=doc.id,
        title=doc.title,
        version_number=version.version_number,
        text="\n\n".join(parts),
    )


@router.get("/documents/{document_id}/file")
def download_file(
    document_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Original file of the active version (the citation's "open the source" link)."""
    doc = _readable_document(db, user, document_id)
    version = doc.active_version
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Versão não encontrada")
    data = _services(request).storage.read(version.file_path)
    safe_name = "".join(ch for ch in version.original_filename if ch.isalnum() or ch in "._- ")
    return Response(
        content=data,
        media_type=version.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name or "documento"}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
