import json
import os
import threading
import time
from pathlib import Path

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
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


def _read_state_file() -> dict:
    if not OAUTH_STATE_FILE.exists():
        return {}
    try:
        data = json.loads(OAUTH_STATE_FILE.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_state_file(data: dict) -> None:
    OAUTH_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = OAUTH_STATE_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, OAUTH_STATE_FILE)


def _prune(data: dict, now: float) -> dict:
    return {
        key: value
        for key, value in data.items()
        if isinstance(value, dict)
        and float(value.get("expires_at", 0)) > now
    }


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
    return settings.CREDENTIALS_DIR / f"token_{slug}.json"

def load_credentials(slug: str) -> Credentials:
    token_path = get_token_path(slug)
    if not token_path.exists():
        raise FileNotFoundError(f"Channel '{slug}' is not authenticated. Missing {token_path}")

    creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path.write_text(creds.to_json(), encoding="utf-8")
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
    get_token_path(slug).write_text(creds.to_json(), encoding="utf-8")
    return creds

def get_youtube_client(slug: str):
    creds = load_credentials(slug)
    return build("youtube", "v3", credentials=creds)

def get_analytics_client(slug: str):
    creds = load_credentials(slug)
    return build("youtubeAnalytics", "v2", credentials=creds)
