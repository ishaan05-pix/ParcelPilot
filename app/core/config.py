from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _path_from_env(name: str, default: str) -> Path:
    value = os.getenv(name, default)
    path = Path(value)
    return path if path.is_absolute() else Path.cwd() / path


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./parcelpilot.db")
    dataset_path: Path = _path_from_env(
        "DATASET_PATH",
        "candidate_pack/AI Agent Assessment - Candidate Pack/ParcelPilot_Assessment_Data.xlsx",
    )
    documents_path: Path = _path_from_env(
        "DOCUMENTS_PATH", "candidate_pack/AI Agent Assessment - Candidate Pack"
    )
    snapshot_override: str = os.getenv("DATASET_SNAPSHOT_TIME", "")
    mistral_api_key: str = os.getenv("MISTRAL_API_KEY", "")
    mistral_model: str = os.getenv("MISTRAL_MODEL", "mistral-large-latest")
    mistral_embedding_model: str = os.getenv("MISTRAL_EMBEDDING_MODEL", "mistral-embed")
    qdrant_url: str = os.getenv("QDRANT_URL", "")
    qdrant_api_key: str = os.getenv("QDRANT_API_KEY", "")
    qdrant_collection: str = os.getenv("QDRANT_COLLECTION", "parcelpilot_documents")
    cors_origins: tuple[str, ...] = tuple(
        x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:8000").split(",") if x.strip()
    )

    def snapshot_time(self) -> datetime | None:
        return datetime.fromisoformat(self.snapshot_override) if self.snapshot_override else None

    def validate_production_integrations(self) -> None:
        missing = []
        if not self.mistral_api_key:
            missing.append("MISTRAL_API_KEY")
        if not self.qdrant_url:
            missing.append("QDRANT_URL")
        if missing:
            raise RuntimeError(f"Missing required production configuration: {', '.join(missing)}")


settings = Settings()
