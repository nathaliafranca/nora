"""Step 1 of ingestion: check the file type and extract its text.

The file type is decided by the file's CONTENT (its first bytes), not by its name, so a
renamed executable can't pass as a PDF. Each extracted block keeps where it came from (page
for PDFs, heading for Markdown/DOCX), which later becomes the citation shown to the user.
"""

import io
import re
import zipfile
from dataclasses import dataclass

from docx import Document as DocxDocument
from pypdf import PdfReader

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MARKDOWN = "text/markdown"
TEXT = "text/plain"


class UnsupportedFileError(ValueError):
    """The file is not one of the accepted types, or is damaged."""


@dataclass(frozen=True)
class TextBlock:
    text: str
    page: int | None = None  # 1-based page number (PDF only)
    section: str | None = None  # nearest heading (Markdown/DOCX)


def detect_mime_type(data: bytes, filename: str) -> str:
    """Return the real type of an uploaded file, or raise UnsupportedFileError."""
    if data.startswith(b"%PDF-"):
        return PDF
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return DOCX
        except zipfile.BadZipFile as exc:
            raise UnsupportedFileError("Arquivo compactado inválido") from exc
        raise UnsupportedFileError("Arquivo compactado que não é um DOCX")
    # Text files: must be valid UTF-8 and contain no NUL bytes (binary files usually do).
    if b"\x00" in data:
        raise UnsupportedFileError("Tipo de arquivo não suportado")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UnsupportedFileError("Texto precisa estar em UTF-8") from exc
    return MARKDOWN if filename.lower().endswith((".md", ".markdown")) else TEXT


def extract_blocks(data: bytes, mime_type: str) -> list[TextBlock]:
    if mime_type == PDF:
        return _extract_pdf(data)
    if mime_type == DOCX:
        return _extract_docx(data)
    if mime_type == MARKDOWN:
        return _extract_markdown(data.decode("utf-8"))
    if mime_type == TEXT:
        return [TextBlock(text=data.decode("utf-8"))]
    raise UnsupportedFileError(f"Tipo não suportado: {mime_type}")


def _extract_pdf(data: bytes) -> list[TextBlock]:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UnsupportedFileError("PDF protegido por senha")
        return [
            TextBlock(text=page.extract_text() or "", page=number)
            for number, page in enumerate(reader.pages, start=1)
        ]
    except UnsupportedFileError:
        raise
    except Exception as exc:  # pypdf raises many different errors for damaged files
        raise UnsupportedFileError("Não foi possível ler o PDF") from exc


_HEADING_STYLE = re.compile(r"^(heading|título)\s*\d", re.IGNORECASE)


def _extract_docx(data: bytes) -> list[TextBlock]:
    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception as exc:
        raise UnsupportedFileError("Não foi possível ler o DOCX") from exc
    blocks: list[TextBlock] = []
    section: str | None = None
    lines: list[str] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = paragraph.style.name if paragraph.style is not None else ""
        if _HEADING_STYLE.match(style or ""):
            if lines:
                blocks.append(TextBlock(text="\n".join(lines), section=section))
                lines = []
            section = text
        lines.append(text)
    if lines:
        blocks.append(TextBlock(text="\n".join(lines), section=section))
    return blocks


_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def _extract_markdown(text: str) -> list[TextBlock]:
    """Split Markdown at headings; each block remembers its heading as the section."""
    blocks: list[TextBlock] = []
    section: str | None = None
    lines: list[str] = []
    for line in text.splitlines():
        match = _MD_HEADING.match(line.strip())
        if match:
            if any(item.strip() for item in lines):
                blocks.append(TextBlock(text="\n".join(lines), section=section))
            lines = []
            section = match.group(2).strip()
        lines.append(line)
    if any(item.strip() for item in lines):
        blocks.append(TextBlock(text="\n".join(lines), section=section))
    return blocks
