from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow, InstalledAppFlow
from googleapiclient.discovery import build

from app.config import settings

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

# Persist the short-lived PKCE handshake so uvicorn --reload (or a worker
# restart) between /oauth/start and Google's callback cannot lose the verifier.
OAUTH_STATE_FILE = settings.CREDENTIALS_DIR / ".oauth_state.json"
OAUTH_STATE_TTL_SECONDS = 600
_state_lock = threading.Lock()
_SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")


class TokenExpiredError(RuntimeError):
    """Raised when a Google OAuth refresh token has expired or been revoked."""


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    temp.write_text(content, encoding="utf-8")
    try:
        os.chmod(temp, 0o600)
    except OSError:
        pass
    os.replace(temp, path)


def _read_state_file() -> dict:
    if not OAUTH_STATE_FILE.exists():
        return {}
    try:
        data = json.loads(OAUTH_STATE_FILE.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_state_file(data: dict) -> None:
    _atomic_write_text(OAUTH_STATE_FILE, json.dumps(data, ensure_ascii=False))


def _prune(data: dict, now: float) -> dict:
    return {
        key: value
        for key, value in data.items()
        if isinstance(value, dict)
        and float(value.get("expires_at", 0)) > now
    }


def prune_expired_oauth_states() -> int:
    """Discard expired PKCE handshake entries on startup or maintenance."""
    now = time.time()
    with _state_lock:
        if not OAUTH_STATE_FILE.exists():
            return 0
        raw = _read_state_file()
        pruned = _prune(raw, now)
        removed = len(raw) - len(pruned)
        if removed > 0:
            _write_state_file(pruned)
        return removed


def save_oauth_state(state: str, channel_id: int, code_verifier: str) -> None:
    now = time.time()
    with _state_lock:
        data = _prune(_read_state_file(), now)
        data[state] = {
            "channel_id": channel_id,
            "code_verifier": code_verifier,
            "expires_at": now + OAUTH_STATE_TTL_SECONDS,
        }
        _write_state_file(data)


def pop_oauth_state(state: str) -> dict | None:
    """Consume a single handshake entry; expired entries are discarded."""
    now = time.time()
    with _state_lock:
        data = _prune(_read_state_file(), now)
        entry = data.pop(state, None)
        _write_state_file(data)
    return entry


def get_token_path(slug: str) -> Path:
    cleaned = (slug or "").strip().lower()
    if not _SAFE_SLUG_RE.match(cleaned):
        raise ValueError(f"Invalid channel slug for token storage: '{slug}'")
    base = settings.CREDENTIALS_DIR.resolve()
    candidate = (base / f"token_{cleaned}.json").resolve()
    if not candidate.is_relative_to(base):
        raise ValueError("Resolved token path escaped credentials directory.")
    return candidate


def save_token_json(slug: str, creds: Credentials) -> Path:
    token_path = get_token_path(slug)
    _atomic_write_text(token_path, creds.to_json())
    return token_path


def load_credentials(slug: str) -> Credentials:
    token_path = get_token_path(slug)
    if not token_path.exists():
        raise FileNotFoundError(
            f"Channel '{slug}' is not authenticated. Reconnect it on /channels."
        )

    creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _atomic_write_text(token_path, creds.to_json())
        except RefreshError as exc:
            raise TokenExpiredError(
                f"OAuth refresh token expired or revoked for '{slug}' "
                "(Google Testing-mode apps expire refresh tokens every 7 days). "
                "Open /channels and click 'Connect YouTube' to re-authorize."
            ) from exc
    return creds


def build_web_oauth_flow(state: str) -> Flow:
    if not settings.CLIENT_SECRETS_FILE.exists():
        raise FileNotFoundError(f"Missing {settings.CLIENT_SECRETS_FILE}")
    flow = Flow.from_client_secrets_file(
        str(settings.CLIENT_SECRETS_FILE),
        scopes=SCOPES,
        state=state,
    )
    flow.redirect_uri = settings.OAUTH_REDIRECT_URI
    return flow


def run_cli_oauth_flow(slug: str) -> Credentials:
    if not settings.CLIENT_SECRETS_FILE.exists():
        raise FileNotFoundError(f"Missing {settings.CLIENT_SECRETS_FILE}")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(settings.CLIENT_SECRETS_FILE),
        scopes=SCOPES,
    )
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    save_token_json(slug, creds)
    return creds


def get_youtube_client(slug: str):
    creds = load_credentials(slug)
    return build("youtube", "v3", credentials=creds)


def get_analytics_client(slug: str):
    creds = load_credentials(slug)
    return build("youtubeAnalytics", "v2", credentials=creds)
