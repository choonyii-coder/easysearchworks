from __future__ import annotations

from typing import Any, Dict, Iterator, List, Optional

from backend.config import settings
from backend.search.retriever import SourceFilter, retrieve
from backend.chat.claude_client import chat, chat_stream


def run_rag(
    query: str,
    history: Optional[List[Dict[str, str]]] = None,
    source_filter: SourceFilter = None,
    top_k: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Full RAG pipeline: retrieve → generate.
    Returns:
        {
            "answer": str,
            "sources": [{"file_name", "source_type", "source_path", "score", "chunk_index"}, ...],
        }
    """
    k = top_k or settings.top_k
    chunks = retrieve(query, top_k=k, source_filter=source_filter)

    answer = chat(query=query, retrieved_chunks=chunks, history=history)

    sources = [
        {
            "file_name": c["metadata"].get("file_name", ""),
            "source_type": c["metadata"].get("source_type", ""),
            "source_path": c["metadata"].get("source_path", ""),
            "score": c["score"],
            "chunk_index": c["metadata"].get("chunk_index", 0),
        }
        for c in chunks
    ]

    return {"answer": answer, "sources": sources}


def run_rag_stream(
    query: str,
    history: Optional[List[Dict[str, str]]] = None,
    source_filter: SourceFilter = None,
    top_k: Optional[int] = None,
) -> tuple[Iterator[str], List[Dict[str, Any]]]:
    """
    Streaming RAG pipeline.
    Returns (text_iterator, sources_list).
    """
    k = top_k or settings.top_k
    chunks = retrieve(query, top_k=k, source_filter=source_filter)

    sources = [
        {
            "file_name": c["metadata"].get("file_name", ""),
            "source_type": c["metadata"].get("source_type", ""),
            "source_path": c["metadata"].get("source_path", ""),
            "score": c["score"],
            "chunk_index": c["metadata"].get("chunk_index", 0),
        }
        for c in chunks
    ]

    stream = chat_stream(query=query, retrieved_chunks=chunks, history=history)
    return stream, sources
