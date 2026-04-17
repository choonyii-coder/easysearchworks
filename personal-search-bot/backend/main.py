from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.chat.rag_chain import run_rag, run_rag_stream
from backend.indexer.local_indexer import (
    index_all_local_files,
    start_file_watcher,
    stop_file_watcher,
)
from backend.indexer.samsung_notes import index_all_samsung_notes
from backend.indexer.onedrive_indexer import start_onedrive_sync_loop, sync_onedrive
from backend.search.vector_store import get_collection_stats

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting indexers and watchers...")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, index_all_local_files)
    await loop.run_in_executor(None, index_all_samsung_notes)
    start_file_watcher()
    start_onedrive_sync_loop()
    yield
    logger.info("Shutting down...")
    stop_file_watcher()


app = FastAPI(
    title="Personal Knowledge Search Bot",
    description="RAG chatbot over Samsung Notes, local files, and OneDrive",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response Models ──────────────────────────────────────────────

class ChatRequest(BaseModel):
    query: str
    history: Optional[List[Dict[str, str]]] = None
    source_filter: Optional[List[str]] = None  # ["samsung", "local", "onedrive"]
    top_k: Optional[int] = None
    stream: bool = False


class SourceInfo(BaseModel):
    file_name: str
    source_type: str
    source_path: str
    score: float
    chunk_index: int


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceInfo]


class IndexStatusResponse(BaseModel):
    samsung_notes: int
    local_files: int
    onedrive_files: int


class IndexRequest(BaseModel):
    source: str  # "local" | "samsung" | "onedrive" | "all"


# ── Endpoints ──────────────────────────────────────────────────────────────

@app.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/status", response_model=IndexStatusResponse)
async def get_status() -> IndexStatusResponse:
    stats = get_collection_stats()
    return IndexStatusResponse(
        samsung_notes=stats["samsung_notes"],
        local_files=stats["local_files"],
        onedrive_files=stats["onedrive_files"],
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest) -> ChatResponse:
    if req.stream:
        raise HTTPException(
            status_code=400,
            detail="Use /api/chat/stream for streaming responses.",
        )
    result = await asyncio.get_event_loop().run_in_executor(
        None,
        lambda: run_rag(
            query=req.query,
            history=req.history,
            source_filter=req.source_filter,
            top_k=req.top_k,
        ),
    )
    return ChatResponse(
        answer=result["answer"],
        sources=[SourceInfo(**s) for s in result["sources"]],
    )


@app.post("/api/chat/stream")
async def chat_stream_endpoint(req: ChatRequest):
    """Server-Sent Events stream for progressive answer delivery."""

    async def generate():
        loop = asyncio.get_event_loop()
        stream, sources = await loop.run_in_executor(
            None,
            lambda: run_rag_stream(
                query=req.query,
                history=req.history,
                source_filter=req.source_filter,
                top_k=req.top_k,
            ),
        )
        # First emit sources metadata
        sources_payload = json.dumps({"type": "sources", "data": sources})
        yield f"data: {sources_payload}\n\n"

        for chunk_text in stream:
            payload = json.dumps({"type": "token", "data": chunk_text})
            yield f"data: {payload}\n\n"

        yield "data: {\"type\": \"done\"}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.post("/api/index")
async def trigger_index(req: IndexRequest, background_tasks: BackgroundTasks) -> Dict[str, Any]:
    """Manually trigger re-indexing of a source."""
    source = req.source.lower()

    def _do_index():
        results: Dict[str, Any] = {}
        if source in ("local", "all"):
            results["local"] = index_all_local_files()
        if source in ("samsung", "all"):
            results["samsung"] = index_all_samsung_notes()
        if source in ("onedrive", "all"):
            results["onedrive"] = sync_onedrive()
        return results

    if source not in ("local", "samsung", "onedrive", "all"):
        raise HTTPException(status_code=400, detail=f"Invalid source: {source}")

    background_tasks.add_task(_do_index)
    return {"message": f"Indexing '{source}' started in background."}
