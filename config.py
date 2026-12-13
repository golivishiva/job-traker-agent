"""Settings. Reads values from a `.env` file (if present) and environment variables.

Why: secrets (API keys) must never be written inside source code.
Companies keep them in environment variables / secret managers.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5-5",
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
}


def _load_dotenv() -> None:
    """Tiny .env loader (so we need no extra library)."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        # real environment variables win over the .env file
        os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Settings:
    provider: str          # none | anthropic | gemini | openai
    api_key: str
    model: str
    openai_base_url: str
    db_path: Path
    resume_path: Path

    @property
    def llm_enabled(self) -> bool:
        return self.provider in DEFAULT_MODELS and bool(self.api_key)


def _resolve(p: str) -> Path:
    path = Path(p)
    return path if path.is_absolute() else ROOT / path


def load_settings() -> Settings:
    _load_dotenv()
    provider = os.environ.get("LLM_PROVIDER", "none").strip().lower() or "none"
    model = os.environ.get("LLM_MODEL", "").strip() or DEFAULT_MODELS.get(provider, "")
    return Settings(
        provider=provider,
        api_key=os.environ.get("LLM_API_KEY", "").strip(),
        model=model,
        openai_base_url=os.environ.get(
            "OPENAI_BASE_URL", "https://api.openai.com/v1/chat/completions"
        ).strip(),
        db_path=_resolve(os.environ.get("DATABASE_PATH", "data/tracker.db")),
        resume_path=_resolve(os.environ.get("RESUME_PATH", "data/resume.json")),
    )
