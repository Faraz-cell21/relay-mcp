"""Read Relay settings from the environment and an optional local file."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


@dataclass(frozen=True)
class Settings:
    groq_model: str
    groq_api_key: str | None = field(default=None, repr=False)


def load_settings(env_file: Path = Path(".env")) -> Settings:
    """Prefer shell variables over values in the working directory's .env."""
    values = {**dotenv_values(env_file), **os.environ}
    model = (values.get("GROQ_MODEL", DEFAULT_GROQ_MODEL) or "").strip()
    if not model:
        raise ValueError("GROQ_MODEL cannot be blank")

    key = (values.get("GROQ_API_KEY") or "").strip()
    return Settings(groq_model=model, groq_api_key=key or None)
