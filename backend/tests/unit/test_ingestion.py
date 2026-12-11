import io

import pytest
from docx import Document as DocxDocument

from app.ingestion.chunking import chunk_blocks, normalize, split_words
from app.ingestion.extract import (
    DOCX,
    MARKDOWN,
    PDF,
    TEXT,
    TextBlock,
    UnsupportedFileError,
    detect_mime_type,
    extract_blocks,
)


# --- chunking ------------------------------------------------------------------------------
def test_split_words_overlaps_consecutive_windows():
    text = " ".join(f"w{i}" for i in range(10))
    windows = split_words(text, size=4, overlap=1)
    assert windows == ["w0 w1 w2 w3", "w3 w4 w5 w6", "w6 w7 w8 w9"]


def test_split_words_short_text_is_one_chunk():
    assert split_words("só três palavras", size=10, overlap=2) == ["só três palavras"]


def test_split_words_rejects_overlap_not_smaller_than_size():
    with pytest.raises(ValueError):
        split_words("a b c", size=3, overlap=3)


def test_normalize_joins_hyphenated_line_breaks_and_spaces():
    assert normalize("infor-\nmação   importante\r\n\n\n\nfim") == "informação importante\n\nfim"


def test_chunks_keep_page_and_section_and_never_cross_blocks():
    blocks = [TextBlock("um dois três", page=1), TextBlock("quatro cinco", page=2)]
    chunks = chunk_blocks(blocks, size=10, overlap=2)
    assert [(c.text, c.page) for c in chunks] == [("um dois três", 1), ("quatro cinco", 2)]


# --- extraction ----------------------------------------------------------------------------
def test_markdown_blocks_carry_their_heading_as_section():
    blocks = extract_blocks("intro\n# Férias\n30 dias\n## Fracionamento\naté 3".encode(), MARKDOWN)
    assert [(b.section, b.text.splitlines()[-1]) for b in blocks] == [
        (None, "intro"),
        ("Férias", "30 dias"),
        ("Fracionamento", "até 3"),
    ]


def test_detect_type_uses_content_not_extension():
    assert detect_mime_type(b"texto simples", "a.md") == MARKDOWN
    assert detect_mime_type(b"texto simples", "a.txt") == TEXT
    with pytest.raises(UnsupportedFileError):
        detect_mime_type(b"MZ\x90\x00\x03\x00binary", "politica.pdf")  # a Windows executable
    with pytest.raises(UnsupportedFileError):
        detect_mime_type("ç".encode("latin-1"), "a.txt")  # not UTF-8


def test_docx_is_detected_and_split_by_headings():
    doc = DocxDocument()
    doc.add_heading("Reembolso", level=1)
    doc.add_paragraph("Prazo de 30 dias.")
    buffer = io.BytesIO()
    doc.save(buffer)
    data = buffer.getvalue()
    assert detect_mime_type(data, "x.docx") == DOCX
    blocks = extract_blocks(data, DOCX)
    assert blocks[0].section == "Reembolso"
    assert "Prazo de 30 dias." in blocks[0].text


def _tiny_pdf(text: str) -> bytes:
    """Build a minimal one-page PDF by hand (enough for pypdf to extract the text)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return bytes(out)


def test_pdf_text_is_extracted_with_page_numbers():
    data = _tiny_pdf("Politica de ferias")
    assert detect_mime_type(data, "a.pdf") == PDF
    blocks = extract_blocks(data, PDF)
    assert blocks[0].page == 1
    assert "Politica de ferias" in blocks[0].text


def test_damaged_pdf_raises_a_clear_error():
    with pytest.raises(UnsupportedFileError):
        extract_blocks(b"%PDF-1.4 garbage", PDF)
