"""Step 2 of ingestion: normalize text and split it into overlapping chunks.

Why chunks? An embedding represents a whole piece of text as one vector. Small pieces give
precise search results; pieces that are too small lose context. Overlap repeats the end of
one chunk at the start of the next, so a sentence cut at the border still appears whole in
one of them.

Sizes are counted in words (a simple, explainable proxy for tokens). Chunks never cross a
TextBlock boundary, so every chunk keeps an exact page/section for its citation.
"""

import re
import unicodedata
from dataclasses import dataclass

from app.ingestion.extract import TextBlock


@dataclass(frozen=True)
class ChunkDraft:
    text: str
    page: int | None
    section: str | None
    word_count: int


_SPACES = re.compile(r"[ \t ]+")
_MANY_NEWLINES = re.compile(r"\n{3,}")
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")


def normalize(text: str) -> str:
    """Clean extracted text without changing its meaning."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _HYPHEN_BREAK.sub(r"\1\2", text)  # "infor-\nmação" -> "informação" (PDF line breaks)
    text = "\n".join(_SPACES.sub(" ", line).strip() for line in text.split("\n"))
    text = _MANY_NEWLINES.sub("\n\n", text)
    # Remove control characters except newlines.
    text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch)[0] != "C")
    return text.strip()


def split_words(text: str, size: int, overlap: int) -> list[str]:
    """Split text into windows of `size` words, each starting `size - overlap` words later."""
    if size <= 0:
        raise ValueError("size must be positive")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and smaller than size")
    words = text.split()
    if not words:
        return []
    step = size - overlap
    windows: list[str] = []
    for start in range(0, len(words), step):
        window = words[start : start + size]
        windows.append(" ".join(window))
        if start + size >= len(words):
            break
    return windows


def chunk_blocks(blocks: list[TextBlock], size: int, overlap: int) -> list[ChunkDraft]:
    chunks: list[ChunkDraft] = []
    for block in blocks:
        clean = normalize(block.text)
        for piece in split_words(clean, size, overlap):
            chunks.append(
                ChunkDraft(
                    text=piece,
                    page=block.page,
                    section=block.section,
                    word_count=len(piece.split()),
                )
            )
    return chunks
