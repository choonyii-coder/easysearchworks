from __future__ import annotations

from typing import Any, Dict, List, Optional
from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings

from backend.config import settings

COLLECTION_SAMSUNG = "samsung_notes"
COLLECTION_LOCAL = "local_files"
COLLECTION_ONEDRIVE = "onedrive_files"
ALL_COLLECTIONS = [COLLECTION_SAMSUNG, COLLECTION_LOCAL, COLLECTION_ONEDRIVE]


@lru_cache(maxsize=1)
def _get_client() -> chromadb.PersistentClient:
    path = str(settings.get_chroma_path())
    return chromadb.PersistentClient(
        path=path,
        settings=ChromaSettings(anonymized_telemetry=False),
    )


def get_collection(name: str) -> chromadb.Collection:
    client = _get_client()
    return client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def upsert_chunks(
    collection_name: str,
    ids: List[str],
    embeddings: List[List[float]],
    documents: List[str],
    metadatas: List[Dict[str, Any]],
) -> None:
    col = get_collection(collection_name)
    col.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas,
    )


def delete_by_source(collection_name: str, source_path: str) -> None:
    col = get_collection(collection_name)
    col.delete(where={"source_path": source_path})


def query_collection(
    collection_name: str,
    query_embedding: List[float],
    n_results: int = 10,
    where: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    col = get_collection(collection_name)
    count = col.count()
    if count == 0:
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
    actual_n = min(n_results, count)
    kwargs: Dict[str, Any] = {
        "query_embeddings": [query_embedding],
        "n_results": actual_n,
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        kwargs["where"] = where
    return col.query(**kwargs)


def get_collection_stats() -> Dict[str, int]:
    return {name: get_collection(name).count() for name in ALL_COLLECTIONS}
