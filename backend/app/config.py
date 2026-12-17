import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    PROJECT_NAME: str = "FlowPilot Engine"
    DEBUG: bool = True
    PORT: int = 8080
    HOST: str = "127.0.0.1"
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = "flowpilot-default-secret-key-change-in-production"
    CORS_ORIGINS: str = "*"

    # Base Paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent
    STORAGE_DIR: Path = BASE_DIR / "storage"
    SCREENSHOT_STORAGE_PATH: Path = STORAGE_DIR / "screenshots"
    SESSION_STORAGE_PATH: Path = STORAGE_DIR / "sessions"

    # Database
    DATABASE_URL: str = f"sqlite+aiosqlite:///{STORAGE_DIR / 'flowpilot.db'}"

    # Browser & Scraping Defaults
    HEADLESS_MODE: bool = True
    BROWSER_TIMEOUT_MS: int = 30000
    BROWSER_CHANNEL: Optional[str] = "chrome"
    DEFAULT_USER_AGENT: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36"
    )
    DEFAULT_SCRAPE_INTERVAL_MINUTES: int = 30

    # Unified Notification Channels
    NTFY_DEFAULT_TOPIC: str = "flowpilot-alerts-default"
    DISCORD_WEBHOOK_URL: Optional[str] = None
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    TELEGRAM_CHAT_ID: Optional[str] = None
    GENERIC_WEBHOOK_URL: Optional[str] = None

    # Multimodal VLM AI Configuration
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    def init_directories(self) -> None:
        """Ensure necessary storage directories exist."""
        self.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        self.SCREENSHOT_STORAGE_PATH.mkdir(parents=True, exist_ok=True)
        self.SESSION_STORAGE_PATH.mkdir(parents=True, exist_ok=True)

settings = Settings()
settings.init_directories()
