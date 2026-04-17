from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.search.embedder import embed_query
from backend.search.vector_store import (
    COLLECTION_LOCAL,
    COLLECTION_ONEDRIVE,
    COLLECTION_SAMSUNG,
    query_collection,
)


SourceFilter = Optional[List[str]]  # e.g. ["samsung", "local", "onedrive"]

SOURCE_MAP = {
    "samsung": COLLECTION_SAMSUNG,
    "local": COLLECTION_LOCAL,
    "onedrive": COLLECTION_ONEDRIVE,
}


def retrieve(
    query: str,
    top_k: int = 10,
    source_filter: SourceFilter = None,
) -> List[Dict[str, Any]]:
    query_emb = embed_query(query)

    collections = (
        [SOURCE_MAP[s] for s in source_filter if s in SOURCE_MAP]
        if source_filter
        else list(SOURCE_MAP.values())
    )

    raw_results: List[Dict[str, Any]] = []
    per_collection_k = max(top_k, 5)

    for col_name in collections:
        result = query_collection(col_name, query_emb, n_results=per_collection_k)
        ids = result["ids"][0]
        docs = result["documents"][0]
        metas = result["metadatas"][0]
        dists = result["distances"][0]

        for chunk_id, doc, meta, dist in zip(ids, docs, metas, dists):
            # cosine distance → similarity score (0-1)
            score = 1.0 - dist
            raw_results.append(
                {
                    "id": chunk_id,
                    "text": doc,
                    "metadata": meta,
                    "score": round(score, 4),
                    "collection": col_name,
                }
            )

    # Sort by score descending, deduplicate by id, take top_k
    seen: set[str] = set()
    merged: List[Dict[str, Any]] = []
    for item in sorted(raw_results, key=lambda x: x["score"], reverse=True):
        if item["id"] not in seen:
            seen.add(item["id"])
            merged.append(item)
        if len(merged) >= top_k:
            break

    return merged
