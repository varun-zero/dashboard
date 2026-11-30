from pathlib import Path
from pydantic_settings import BaseSettings

ROOT_DIR = Path(__file__).resolve().parents[2]

class Settings(BaseSettings):
    APP_NAME: str = "YT Shorts Command Center"
    DATABASE_URL: str = f"sqlite:///{ROOT_DIR / 'yt_command_center.db'}"
    CREDENTIALS_DIR: Path = ROOT_DIR / "credentials"
    CLIENT_SECRETS_FILE: Path = ROOT_DIR / "credentials" / "client_secrets.json"
    STORAGE_RAW_DIR: Path = ROOT_DIR / "storage" / "raw_leads"
    STORAGE_READY_DIR: Path = ROOT_DIR / "storage" / "ready_edits"
    STORAGE_ARCHIVE_DIR: Path = ROOT_DIR / "storage" / "archive"
    OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/channels/oauth/callback"
    FRONTEND_URL: str = "http://localhost:3000"

    # Daily YouTube Data API v3 project buckets (reset midnight PT)
    DAILY_UPLOAD_QUOTA: int = 100
    DAILY_SEARCH_QUOTA: int = 100
    DAILY_GENERAL_QUOTA: int = 10000

    # Manual upload gate. Keep false during Week 1 ramp-up.
    AUTO_PUBLISH_ENABLED: bool = False

    class Config:
        env_file = ".env"

settings = Settings()
for d in [
    settings.CREDENTIALS_DIR,
    settings.STORAGE_RAW_DIR,
    settings.STORAGE_READY_DIR,
    settings.STORAGE_ARCHIVE_DIR,
]:
    d.mkdir(parents=True, exist_ok=True)
