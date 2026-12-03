"""Settings: environment variables (.env) + YAML files under config/."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_prefix="MEVZUATAI_", extra="ignore"
    )

    data_dir: Path = ROOT / "data"
    config_dir: Path = ROOT / "config"
    eval_dir: Path = ROOT / "eval"

    database_url: str = "postgresql+psycopg://mevzuatai:mevzuatai@localhost:5433/mevzuatai"
    qdrant_url: str = "http://localhost:6333"

    llm_provider: str = "ollama"  # ollama | openai | anthropic
    ollama_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:7b"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"

    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    device: str = "auto"  # auto | cpu | mps | cuda

    admin_username: str = "admin"
    admin_password_hash: str | None = None
    session_secret: str = "change-me"

    user_agent: str = "MevzuatAI-AcademicProject/0.1 (university course project; higher-education regulation research)"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def manifest_path(self) -> Path:
        return self.data_dir / "manifest.jsonl"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_yaml(name: str, config_dir: Path | None = None) -> dict[str, Any]:
    path = (config_dir or get_settings().config_dir) / name
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a mapping")
    return data
