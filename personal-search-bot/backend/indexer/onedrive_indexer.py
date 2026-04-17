from __future__ import annotations

import hashlib
import io
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
import msal

from backend.config import settings
from backend.indexer.chunker import chunk_text
from backend.search.embedder import embed_texts
from backend.search.vector_store import (
    COLLECTION_ONEDRIVE,
    delete_by_source,
    upsert_chunks,
)

logger = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
TOKEN_CACHE_FILE = Path(".onedrive_token_cache.json")

SUPPORTED_MIME_TYPES = {
    "text/plain",
    "text/markdown",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "image/jpeg",
    "image/png",
}

EXTENSION_MIME_MAP = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


class OneDriveClient:
    def __init__(self) -> None:
        self._token: Optional[str] = None
        self._token_expiry: float = 0.0
        self._delta_link: Optional[str] = None
        cache = msal.SerializableTokenCache()
        if TOKEN_CACHE_FILE.exists():
            cache.deserialize(TOKEN_CACHE_FILE.read_text())
        self._app = msal.PublicClientApplication(
            settings.microsoft_client_id,
            authority=f"https://login.microsoftonline.com/{settings.microsoft_tenant_id}",
            token_cache=cache,
        )
        self._cache = cache

    def _save_cache(self) -> None:
        if self._cache.has_state_changed:
            TOKEN_CACHE_FILE.write_text(self._cache.serialize())

    def get_access_token(self) -> str:
        if self._token and time.time() < self._token_expiry - 60:
            return self._token

        accounts = self._app.get_accounts()
        if accounts:
            result = self._app.acquire_token_silent(
                ["Files.Read", "offline_access"], account=accounts[0]
            )
        else:
            result = self._app.acquire_token_by_refresh_token(
                settings.onedrive_refresh_token,
                scopes=["Files.Read", "offline_access"],
            )

        if not result or "access_token" not in result:
            raise RuntimeError(f"OneDrive auth failed: {result}")

        self._token = result["access_token"]
        self._token_expiry = time.time() + result.get("expires_in", 3600)
        self._save_cache()
        return self._token

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.get_access_token()}"}

    def list_drive_items_delta(self) -> List[Dict[str, Any]]:
        """Fetch changed items since last delta sync."""
        url = self._delta_link or f"{GRAPH_BASE}/me/drive/root/delta"
        items: List[Dict[str, Any]] = []

        while url:
            resp = requests.get(url, headers=self._headers(), timeout=30)
            resp.raise_for_status()
            data = resp.json()
            items.extend(data.get("value", []))
            url = data.get("@odata.nextLink")
            self._delta_link = data.get("@odata.deltaLink", self._delta_link)

        return items

    def download_file(self, item_id: str) -> bytes:
        url = f"{GRAPH_BASE}/me/drive/items/{item_id}/content"
        resp = requests.get(url, headers=self._headers(), timeout=60)
        resp.raise_for_status()
        return resp.content


_client: Optional[OneDriveClient] = None
_client_lock = threading.Lock()


def _get_client() -> OneDriveClient:
    global _client
    with _client_lock:
        if _client is None:
            _client = OneDriveClient()
    return _client


def _extract_text_from_bytes(content: bytes, ext: str) -> Optional[str]:
    ext = ext.lower()
    try:
        if ext in {".txt", ".md"}:
            return content.decode("utf-8", errors="ignore")
        if ext == ".pdf":
            import pdfplumber
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                return "\n\n".join(p.extract_text() or "" for p in pdf.pages)
        if ext == ".docx":
            from docx import Document
            doc = Document(io.BytesIO(content))
            return "\n".join(p.text for p in doc.paragraphs)
        if ext == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
            rows = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    r = "\t".join(str(c) for c in row if c is not None)
                    if r.strip():
                        rows.append(r)
            return "\n".join(rows)
        if ext == ".pptx":
            from pptx import Presentation
            prs = Presentation(io.BytesIO(content))
            texts = []
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text:
                        texts.append(shape.text)
            return "\n".join(texts)
        if ext in {".jpg", ".jpeg", ".png"}:
            from backend.indexer.local_indexer import _azure_ocr, _google_ocr
            # Write to tmp and OCR
            import tempfile
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f:
                f.write(content)
                tmp = Path(f.name)
            provider = settings.ocr_provider.lower()
            if provider == "azure":
                return _azure_ocr(tmp)
            if provider == "google":
                return _google_ocr(tmp)
    except Exception as e:
        logger.warning("Extract text failed for ext=%s: %s", ext, e)
    return None


def _make_chunk_id(item_id: str, chunk_index: int) -> str:
    h = hashlib.md5(item_id.encode()).hexdigest()[:8]
    return f"onedrive_{h}_{chunk_index}"


def _index_item(item: Dict[str, Any]) -> int:
    if item.get("deleted"):
        item_id = item.get("id", "")
        source_path = item.get("parentReference", {}).get("path", "") + "/" + item.get("name", item_id)
        delete_by_source(COLLECTION_ONEDRIVE, source_path)
        logger.info("Removed OneDrive item: %s", source_path)
        return 0

    name = item.get("name", "")
    ext = Path(name).suffix.lower()
    if ext not in EXTENSION_MIME_MAP:
        return 0

    item_id = item["id"]
    source_path = item.get("parentReference", {}).get("path", "") + "/" + name
    modified_at = item.get("lastModifiedDateTime", "")

    try:
        client = _get_client()
        content = client.download_file(item_id)
    except Exception as e:
        logger.warning("Failed to download OneDrive item %s: %s", name, e)
        return 0

    text = _extract_text_from_bytes(content, ext)
    if not text or not text.strip():
        return 0

    extra = {
        "file_name": name,
        "onedrive_item_id": item_id,
        "modified_at": modified_at,
    }
    chunks = chunk_text(
        text=text,
        source_path=source_path,
        source_type="onedrive",
        extra_metadata=extra,
    )
    if not chunks:
        return 0

    texts = [c["text"] for c in chunks]
    embeddings = embed_texts(texts)
    ids = [_make_chunk_id(item_id, c["metadata"]["chunk_index"]) for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    delete_by_source(COLLECTION_ONEDRIVE, source_path)
    upsert_chunks(COLLECTION_ONEDRIVE, ids, embeddings, texts, metadatas)
    logger.info("Indexed %d chunks from OneDrive: %s", len(chunks), name)
    return len(chunks)


def sync_onedrive() -> int:
    """Delta sync OneDrive. Returns number of chunks added/updated."""
    if not settings.microsoft_client_id:
        logger.warning("Microsoft client ID not configured. Skipping OneDrive sync.")
        return 0
    try:
        client = _get_client()
        items = client.list_drive_items_delta()
    except Exception as e:
        logger.error("OneDrive sync failed: %s", e)
        return 0

    total = 0
    for item in items:
        if "file" in item:  # skip folders
            total += _index_item(item)

    logger.info("OneDrive sync complete. Total chunks: %d", total)
    return total


def start_onedrive_sync_loop() -> threading.Thread:
    """Start a background thread that syncs OneDrive every N seconds."""
    def _loop() -> None:
        while True:
            try:
                sync_onedrive()
            except Exception as e:
                logger.error("OneDrive sync loop error: %s", e)
            time.sleep(settings.onedrive_sync_interval)

    t = threading.Thread(target=_loop, daemon=True, name="onedrive-sync")
    t.start()
    return t
