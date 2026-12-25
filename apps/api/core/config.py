"""Application configuration loaded from environment and YAML config files."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = REPO_ROOT / "config"


def _load_yaml(filename: str) -> dict[str, Any]:
    path = CONFIG_DIR / filename
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def is_placeholder(secret: str) -> bool:
    """Whether a secret is empty, or one of the examples that are public in this repository."""
    return not secret.strip() or secret == "pramaan-dev-salt" or secret.startswith("change_me")


class Settings(BaseSettings):
    """Runtime settings for the Pramaan FastAPI application."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./pramaan.db"
    use_mm_llm: bool = False
    hash_salt: str = "pramaan-dev-salt"
    admin_bearer_token: str = "change_me_local_admin_token"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    max_text_chars: int = Field(default=5000)
    max_image_bytes: int = Field(default=5 * 1024 * 1024)
    allowed_image_mime_types: tuple[str, ...] = (
        "image/jpeg",
        "image/png",
        "image/webp",
    )

    models_config: dict[str, Any] = Field(default_factory=lambda: _load_yaml("models.yaml"))
    thresholds_config: dict[str, Any] = Field(default_factory=lambda: _load_yaml("thresholds.yaml"))
    sources_config: dict[str, Any] = Field(default_factory=lambda: _load_yaml("sources.yaml"))
    languages_config: dict[str, Any] = Field(default_factory=lambda: _load_yaml("languages.yaml"))

    def check_production(self) -> None:
        """Refuse to start a public server with secrets anyone can read in this repository."""
        if self.app_env.strip().lower() in ("", "development"):  # any other name is public
            return
        bad = [k for k in ("admin_bearer_token", "hash_salt") if is_placeholder(getattr(self, k))]
        if len(self.admin_bearer_token) < 24 and "admin_bearer_token" not in bad:
            raise RuntimeError(
                f"APP_ENV={self.app_env}: ADMIN_BEARER_TOKEN needs at least 24 characters"
            )
        if bad:
            names = " and ".join(b.upper() for b in bad)
            raise RuntimeError(f"APP_ENV={self.app_env}: set {names} before going online")

    @property
    def cors_origin_list(self) -> list[str]:
        """Return configured CORS origin strings."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance after loading .env defaults."""
    _load_dotenv_if_present()
    return Settings()


def _load_dotenv_if_present() -> None:
    env_path = REPO_ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        clean_key = key.strip()
        clean_val = value.strip().strip('"').strip("'")
        if clean_key and clean_val:
            os.environ.setdefault(clean_key, clean_val)
