from __future__ import annotations

import hashlib
import io
import logging
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional

from backend.config import settings
from backend.indexer.chunker import chunk_text
from backend.search.embedder import embed_texts
from backend.search.vector_store import (
    COLLECTION_SAMSUNG,
    delete_by_source,
    upsert_chunks,
)

logger = logging.getLogger(__name__)


def _parse_xml_text(xml_bytes: bytes) -> str:
    """Extract plain text from Samsung Note XML content."""
    try:
        root = ET.fromstring(xml_bytes)
        texts: List[str] = []
        for elem in root.iter():
            if elem.text and elem.text.strip():
                texts.append(elem.text.strip())
            if elem.tail and elem.tail.strip():
                texts.append(elem.tail.strip())
        return "\n".join(texts)
    except ET.ParseError:
        return xml_bytes.decode("utf-8", errors="ignore")


def _ocr_image_bytes(image_bytes: bytes, filename: str) -> Optional[str]:
    """OCR image bytes using configured provider."""
    provider = settings.ocr_provider.lower()
    if provider == "azure":
        return _azure_ocr_bytes(image_bytes)
    if provider == "google":
        return _google_ocr_bytes(image_bytes)
    return None


def _azure_ocr_bytes(image_bytes: bytes) -> Optional[str]:
    if not settings.azure_vision_key or not settings.azure_vision_endpoint:
        logger.warning("Azure Vision credentials not configured.")
        return None
    import time
    from azure.cognitiveservices.vision.computervision import ComputerVisionClient
    from azure.cognitiveservices.vision.computervision.models import OperationStatusCodes
    from msrest.authentication import CognitiveServicesCredentials

    client = ComputerVisionClient(
        settings.azure_vision_endpoint,
        CognitiveServicesCredentials(settings.azure_vision_key),
    )
    stream = io.BytesIO(image_bytes)
    response = client.read_in_stream(stream, raw=True)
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


def _google_ocr_bytes(image_bytes: bytes) -> Optional[str]:
    try:
        from google.cloud import vision
    except ImportError:
        logger.warning("google-cloud-vision not installed.")
        return None
    client = vision.ImageAnnotatorClient()
    image = vision.Image(content=image_bytes)
    response = client.document_text_detection(image=image)
    return response.full_text_annotation.text or None


def parse_snote(snote_path: Path) -> List[dict]:
    """
    Parse a .snote file (zip archive) and return list of
    {"text": str, "source": str, "page": int} dicts.
    """
    results: List[dict] = []
    if not zipfile.is_zipfile(snote_path):
        logger.warning("%s is not a valid zip/snote file.", snote_path)
        return results

    with zipfile.ZipFile(snote_path, "r") as zf:
        names = zf.namelist()

        # Collect XML content files (text notes)
        xml_files = [n for n in names if n.endswith(".xml") and "content" in n.lower()]
        for i, xf in enumerate(sorted(xml_files)):
            raw = zf.read(xf)
            text = _parse_xml_text(raw)
            if text.strip():
                results.append({"text": text, "source": xf, "page": i})

        # If no text found, try root XML
        if not results:
            root_xmls = [n for n in names if n.endswith(".xml")]
            for i, xf in enumerate(root_xmls):
                raw = zf.read(xf)
                text = _parse_xml_text(raw)
                if text.strip():
                    results.append({"text": text, "source": xf, "page": i})

        # Image files → OCR (handwriting)
        image_exts = {".jpg", ".jpeg", ".png", ".bmp", ".gif"}
        image_files = [n for n in names if Path(n).suffix.lower() in image_exts]
        for i, img_name in enumerate(sorted(image_files)):
            image_bytes = zf.read(img_name)
            text = _ocr_image_bytes(image_bytes, img_name)
            if text and text.strip():
                results.append({"text": text, "source": img_name, "page": len(results) + i})

    return results


def _make_chunk_id(source_path: str, sub_source: str, chunk_index: int) -> str:
    h = hashlib.md5(f"{source_path}:{sub_source}".encode()).hexdigest()[:8]
    return f"samsung_{h}_{chunk_index}"


def index_snote(snote_path: Path) -> int:
    """Index a single .snote file. Returns number of chunks indexed."""
    pages = parse_snote(snote_path)
    if not pages:
        return 0

    all_chunks: List[dict] = []
    for page in pages:
        extra = {
            "file_name": snote_path.name,
            "sub_source": page["source"],
            "page": page["page"],
        }
        chunks = chunk_text(
            text=page["text"],
            source_path=str(snote_path),
            source_type="samsung",
            extra_metadata=extra,
        )
        all_chunks.extend(chunks)

    if not all_chunks:
        return 0

    texts = [c["text"] for c in all_chunks]
    embeddings = embed_texts(texts)
    ids = [
        _make_chunk_id(
            str(snote_path),
            c["metadata"].get("sub_source", ""),
            c["metadata"]["chunk_index"],
        )
        for c in all_chunks
    ]
    metadatas = [c["metadata"] for c in all_chunks]

    delete_by_source(COLLECTION_SAMSUNG, str(snote_path))
    upsert_chunks(COLLECTION_SAMSUNG, ids, embeddings, texts, metadatas)
    logger.info("Indexed %d chunks from Samsung Note: %s", len(all_chunks), snote_path)
    return len(all_chunks)


def index_all_samsung_notes() -> int:
    """Index all .snote files from the configured backup path."""
    backup_path = settings.get_samsung_notes_path()
    if not backup_path or not backup_path.exists():
        logger.warning("Samsung Notes backup path not configured or does not exist.")
        return 0

    total = 0
    for snote_file in backup_path.rglob("*.snote"):
        total += index_snote(snote_file)
    logger.info("Samsung Notes total indexed: %d chunks", total)
    return total
