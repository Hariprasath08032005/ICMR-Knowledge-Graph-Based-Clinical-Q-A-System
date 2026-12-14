"""Application configuration loaded safely from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, SecretStr

PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_FILE = PROJECT_ROOT / ".env"

if _ENV_FILE.is_file():
    load_dotenv(dotenv_path=_ENV_FILE, override=False)


class Settings(BaseModel):
    """Typed application settings with non-fatal credential validation."""

    project_name: str = "Knowledge Graph-Based Clinical Q&A Pipeline"
    app_version: str = "0.1.0"

    neo4j_uri: str = ""
    neo4j_username: str = ""
    neo4j_password: SecretStr = SecretStr("")
    neo4j_database: str = "neo4j"

    llm_provider: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""

    chunk_size: int = 1000
    chunk_overlap: int = 150
    short_text_threshold: int = 60

    data_dir: Path = PROJECT_ROOT / "data"

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from current environment variables without failing on missing secrets."""
        return cls(
            neo4j_uri=os.getenv("NEO4J_URI", "").strip(),
            neo4j_username=os.getenv("NEO4J_USERNAME", "").strip(),
            neo4j_password=SecretStr(os.getenv("NEO4J_PASSWORD", "").strip()),
            neo4j_database=os.getenv("NEO4J_DATABASE", "neo4j").strip() or "neo4j",
            llm_provider=os.getenv("LLM_PROVIDER", "").strip(),
            llm_api_key=SecretStr(os.getenv("LLM_API_KEY", "").strip()),
            llm_model=os.getenv("LLM_MODEL", "").strip(),
            chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "150")),
            short_text_threshold=int(os.getenv("SHORT_TEXT_THRESHOLD", "60")),
        )

    @property
    def missing_neo4j_fields(self) -> list[str]:
        """Return names of missing Neo4j configuration variables."""
        missing: list[str] = []
        if not self.neo4j_uri:
            missing.append("NEO4J_URI")
        if not self.neo4j_username:
            missing.append("NEO4J_USERNAME")
        if not self.neo4j_password.get_secret_value():
            missing.append("NEO4J_PASSWORD")
        return missing

    @property
    def is_neo4j_configured(self) -> bool:
        """Return True when minimum Neo4j connection variables are set."""
        return len(self.missing_neo4j_fields) == 0

    @property
    def missing_llm_fields(self) -> list[str]:
        """Return names of missing LLM configuration variables."""
        missing: list[str] = []
        if not self.llm_provider:
            missing.append("LLM_PROVIDER")
        if not self.llm_api_key.get_secret_value():
            missing.append("LLM_API_KEY")
        if not self.llm_model:
            missing.append("LLM_MODEL")
        return missing

    @property
    def is_llm_configured(self) -> bool:
        """Return True when LLM provider, key, and model are set."""
        return len(self.missing_llm_fields) == 0


def get_settings() -> Settings:
    """Return current application settings."""
    return Settings.from_env()
