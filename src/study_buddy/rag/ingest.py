"""Document text extraction and chunking."""

from __future__ import annotations

import io
import re
from pathlib import PurePath

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from study_buddy.domain.models import Chunk
from study_buddy.exceptions import IngestionError

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")
_SUPPORTED = {".pdf", ".txt", ".md"}


def extract_pages(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    suffix = PurePath(filename).suffix.lower()
    if suffix not in _SUPPORTED:
        raise IngestionError(f"Unsupported file type {suffix!r}. Use PDF, TXT or MD.")
    if suffix == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            pages: list[tuple[int | None, str]] = [
                (i + 1, (p.extract_text() or "").strip()) for i, p in enumerate(reader.pages)
            ]
        except (PyPdfError, ValueError, OSError) as exc:
            raise IngestionError(f"Could not read PDF: {exc}") from exc
    else:
        pages = [(None, data.decode("utf-8", errors="replace").strip())]
    pages = [(n, t) for n, t in pages if t]
    if not pages:
        raise IngestionError("No extractable text found (scanned PDFs need OCR).")
    return pages


def chunk_text(text: str, *, size: int, overlap: int) -> list[str]:
    """Sentence-aware greedy packing with a character-bounded overlap between chunks."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than chunk size")
    sentences = [s.strip() for s in _SENTENCE_RE.split(text) if s and s.strip()]
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for sentence in sentences:
        if length + len(sentence) + 1 > size and current:
            chunks.append(" ".join(current))
            tail: list[str] = []
            tail_len = 0
            for prev in reversed(current):
                if tail_len + len(prev) > overlap:
                    break
                tail.insert(0, prev)
                tail_len += len(prev) + 1
            current, length = tail, tail_len
        current.append(sentence)
        length += len(sentence) + 1
    if current:
        chunks.append(" ".join(current))
    return chunks


def build_chunks(
    document_id: str, filename: str, data: bytes, *, size: int, overlap: int
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page, text in extract_pages(filename, data):
        for piece in chunk_text(text, size=size, overlap=overlap):
            chunks.append(Chunk(document_id=document_id, index=len(chunks), page=page, text=piece))
    return chunks
