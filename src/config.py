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
    # Extraction returns JSON strings with escaped quotes, so long paragraphs
    # consume many tokens — 800 truncated the output and broke parsing.
    groq_max_tokens: int = 4096

    # Visible by default so the user can watch the agent browse. Set
    # OB_BROWSER_HEADLESS=true for background/CI use.
    browser_headless: bool = False
    # Small delay between Playwright actions so a human can follow along.
    browser_slow_mo: int = 300
    browser_timeout: int = 30_000  # milliseconds

    # Stream the browser's screen into the web UI over the existing WebSocket.
    browser_live_view: bool = True
    browser_screencast_fps: int = 4
    browser_screencast_quality: int = 60

    max_steps: int = 10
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
