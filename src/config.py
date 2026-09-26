from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application configuration.

    Values are loaded from environment variables or a .env file.
    """

    groq_api_key: str = ""
    groq_model: str = "qwen/qwen3.8-27b"
    groq_max_tokens: int = 800

    browser_headless: bool = True
    browser_slow_mo: int = 0
    browser_timeout: int = 30_000  # milliseconds

    max_steps: int = 5
    max_verify_retries: int = 3

    log_dir: str = "logs"

    model_config = {"env_prefix": "OB_", "env_file": ".env"}


def load_settings() -> Settings:
    """Load settings from .env file if present, then from environment."""
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    return Settings(
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
    )
