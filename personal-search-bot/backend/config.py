from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import List


class Settings(BaseSettings):
    # Anthropic
    anthropic_api_key: str = ""

    # Microsoft / OneDrive
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant_id: str = "common"
    onedrive_refresh_token: str = ""

    # OCR
    ocr_provider: str = "azure"  # "azure" or "google"
    azure_vision_key: str = ""
    azure_vision_endpoint: str = ""
    google_vision_credentials: str = ""

    # Paths
    local_watch_paths: str = ""
    samsung_notes_backup_path: str = ""
    chroma_db_path: str = "./data/chromadb"

    # Indexing
    chunk_size: int = 512
    chunk_overlap: int = 50
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    top_k: int = 10
    onedrive_sync_interval: int = 900  # seconds (15 minutes)

    # Chat
    max_history_turns: int = 10

    @field_validator("local_watch_paths", mode="before")
    @classmethod
    def parse_paths(cls, v: str) -> str:
        return v or ""

    def get_watch_paths(self) -> List[Path]:
        if not self.local_watch_paths:
            return []
        return [Path(p.strip()) for p in self.local_watch_paths.split(",") if p.strip()]

    def get_samsung_notes_path(self) -> Path | None:
        if not self.samsung_notes_backup_path:
            return None
        return Path(self.samsung_notes_backup_path)

    def get_chroma_path(self) -> Path:
        return Path(self.chroma_db_path)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
