from __future__ import annotations

import re
from typing import List

from backend.config import settings


def _split_by_tokens_approx(text: str, chunk_size: int, overlap: int) -> List[str]:
    """Approximate token-based split using whitespace tokenization (fast, no model needed)."""
    words = text.split()
    if not words:
        return []

    chunks: List[str] = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        chunks.append(chunk)
        next_start = start + chunk_size - overlap
        if next_start <= start:
            next_start = start + 1
        start = next_start

    return chunks


def _clean_text(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


def chunk_text(
    text: str,
    source_path: str,
    source_type: str,
    extra_metadata: dict | None = None,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> List[dict]:
    """
    Split text into chunks and attach metadata.

    Returns list of dicts:
        {
            "text": str,
            "metadata": {
                "source_path": str,
                "source_type": str,   # "local" | "samsung" | "onedrive"
                "chunk_index": int,
                ...extra_metadata,
            }
        }
    """
    cs = chunk_size or settings.chunk_size
    ov = overlap or settings.chunk_overlap
    cleaned = _clean_text(text)
    raw_chunks = _split_by_tokens_approx(cleaned, cs, ov)

    results: List[dict] = []
    for i, chunk in enumerate(raw_chunks):
        if not chunk.strip():
            continue
        meta: dict = {
            "source_path": source_path,
            "source_type": source_type,
            "chunk_index": i,
        }
        if extra_metadata:
            meta.update(extra_metadata)
        results.append({"text": chunk, "metadata": meta})

    return results
