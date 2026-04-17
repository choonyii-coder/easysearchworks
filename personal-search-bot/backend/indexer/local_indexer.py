from __future__ import annotations

import hashlib
import logging
import threading
from pathlib import Path
from typing import Dict, List, Optional

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from backend.config import settings
from backend.indexer.chunker import chunk_text
from backend.search.embedder import embed_texts
from backend.search.vector_store import (
    COLLECTION_LOCAL,
    delete_by_source,
    upsert_chunks,
)

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx", ".xlsx", ".pptx", ".jpg", ".jpeg", ".png"}


def _extract_text(path: Path) -> Optional[str]:
    ext = path.suffix.lower()
    try:
        if ext in {".txt", ".md"}:
            return path.read_text(encoding="utf-8", errors="ignore")
        if ext == ".pdf":
            return _extract_pdf(path)
        if ext == ".docx":
            return _extract_docx(path)
        if ext == ".xlsx":
            return _extract_xlsx(path)
        if ext == ".pptx":
            return _extract_pptx(path)
        if ext in {".jpg", ".jpeg", ".png"}:
            return _ocr_image(path)
    except Exception as e:
        logger.warning("Failed to extract %s: %e", path, e)
    return None


def _extract_pdf(path: Path) -> str:
    import pdfplumber

    pages: List[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                pages.append(text)
    return "\n\n".join(pages)


def _extract_docx(path: Path) -> str:
    from docx import Document

    doc = Document(str(path))
    return "\n".join(p.text for p in doc.paragraphs)


def _extract_xlsx(path: Path) -> str:
    from openpyxl import load_workbook

    wb = load_workbook(str(path), data_only=True, read_only=True)
    rows: List[str] = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            row_text = "\t".join(str(c) for c in row if c is not None)
            if row_text.strip():
                rows.append(row_text)
    return "\n".join(rows)


def _extract_pptx(path: Path) -> str:
    from pptx import Presentation

    prs = Presentation(str(path))
    texts: List[str] = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text:
                texts.append(shape.text)
    return "\n".join(texts)


def _ocr_image(path: Path) -> Optional[str]:
    provider = settings.ocr_provider.lower()
    if provider == "azure":
        return _azure_ocr(path)
    if provider == "google":
        return _google_ocr(path)
    return None


def _azure_ocr(path: Path) -> Optional[str]:
    if not settings.azure_vision_key or not settings.azure_vision_endpoint:
        logger.warning("Azure Vision credentials not configured.")
        return None
    from azure.cognitiveservices.vision.computervision import ComputerVisionClient
    from azure.cognitiveservices.vision.computervision.models import OperationStatusCodes
    from msrest.authentication import CognitiveServicesCredentials
    import time

    client = ComputerVisionClient(
        settings.azure_vision_endpoint,
        CognitiveServicesCredentials(settings.azure_vision_key),
    )
    with open(path, "rb") as f:
        response = client.read_in_stream(f, raw=True)

    op_id = response.headers["Operation-Location"].split("/")[-1]
    for _ in range(20):
        result = client.get_read_result(op_id)
        if result.status not in [OperationStatusCodes.running, OperationStatusCodes.not_started]:
            break
        time.sleep(1)

    if result.status == OperationStatusCodes.succeeded:
        lines = [
            line.text
            for page in result.analyze_result.read_results
            for line in page.lines
        ]
        return "\n".join(lines)
    return None


def _google_ocr(path: Path) -> Optional[str]:
    try:
        from google.cloud import vision
    except ImportError:
        logger.warning("google-cloud-vision not installed.")
        return None
    client = vision.ImageAnnotatorClient()
    with open(path, "rb") as f:
        content = f.read()
    image = vision.Image(content=content)
    response = client.document_text_detection(image=image)
    return response.full_text_annotation.text or None


def _make_chunk_id(source_path: str, chunk_index: int) -> str:
    h = hashlib.md5(source_path.encode()).hexdigest()[:8]
    return f"local_{h}_{chunk_index}"


def index_file(path: Path) -> int:
    """Index a single file. Returns number of chunks indexed."""
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return 0

    text = _extract_text(path)
    if not text or not text.strip():
        return 0

    stat = path.stat()
    extra = {
        "file_name": path.name,
        "modified_at": str(stat.st_mtime),
    }
    chunks = chunk_text(
        text=text,
        source_path=str(path),
        source_type="local",
        extra_metadata=extra,
    )
    if not chunks:
        return 0

    texts = [c["text"] for c in chunks]
    embeddings = embed_texts(texts)
    ids = [_make_chunk_id(str(path), c["metadata"]["chunk_index"]) for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    delete_by_source(COLLECTION_LOCAL, str(path))
    upsert_chunks(COLLECTION_LOCAL, ids, embeddings, texts, metadatas)
    logger.info("Indexed %d chunks from %s", len(chunks), path)
    return len(chunks)


def remove_file(path: Path) -> None:
    delete_by_source(COLLECTION_LOCAL, str(path))
    logger.info("Removed index for %s", path)


class _LocalFileEventHandler(FileSystemEventHandler):
    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            index_file(Path(str(event.src_path)))

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            index_file(Path(str(event.src_path)))

    def on_deleted(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            remove_file(Path(str(event.src_path)))

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            remove_file(Path(str(event.src_path)))
            index_file(Path(str(event.dest_path)))


_observer: Optional[Observer] = None
_observer_lock = threading.Lock()


def index_all_local_files() -> Dict[str, int]:
    """Full re-index of all configured watch paths."""
    totals: Dict[str, int] = {}
    for watch_path in settings.get_watch_paths():
        if not watch_path.exists():
            logger.warning("Watch path does not exist: %s", watch_path)
            continue
        count = 0
        for p in watch_path.rglob("*"):
            if p.is_file():
                count += index_file(p)
        totals[str(watch_path)] = count
        logger.info("Indexed %d chunks from %s", count, watch_path)
    return totals


def start_file_watcher() -> None:
    global _observer
    with _observer_lock:
        if _observer is not None:
            return
        watch_paths = settings.get_watch_paths()
        if not watch_paths:
            logger.info("No local watch paths configured.")
            return
        _observer = Observer()
        handler = _LocalFileEventHandler()
        for wp in watch_paths:
            if wp.exists():
                _observer.schedule(handler, str(wp), recursive=True)
                logger.info("Watching: %s", wp)
        _observer.start()


def stop_file_watcher() -> None:
    global _observer
    with _observer_lock:
        if _observer is not None:
            _observer.stop()
            _observer.join()
            _observer = None
