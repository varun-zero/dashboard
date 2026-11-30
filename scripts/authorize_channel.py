"""CLI fallback for the YouTube OAuth flow (no browser web callback needed).

Only works with a Google Cloud **Desktop app** OAuth client (the JSON has an
"installed" key). For a **Web application** client ("web" key), use the
dashboard button on /channels instead; this script will refuse to run.

Usage:
    python scripts/authorize_channel.py <channel-slug>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.services.youtube_auth import get_token_path, run_cli_oauth_flow  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: python {Path(__file__).name} <channel-slug>")
        return 2

    slug = sys.argv[1].strip()
    if not settings.CLIENT_SECRETS_FILE.exists():
        print(f"ERROR: missing {settings.CLIENT_SECRETS_FILE}")
        print("Download your OAuth client JSON from Google Cloud Console and save it there.")
        return 1

    try:
        # utf-8-sig tolerates a BOM if the JSON was saved by a Windows editor.
        client_config = json.loads(settings.CLIENT_SECRETS_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: could not read {settings.CLIENT_SECRETS_FILE}: {exc}")
        return 1

    if "web" in client_config and "installed" not in client_config:
        print("ERROR: client_secrets.json is a 'Web application' OAuth client ('web' key).")
        print("This CLI fallback only supports 'Desktop app' clients ('installed' key).")
        print("Use the dashboard instead: open http://localhost:3000/channels and click")
        print("'Connect YouTube Account (OAuth)' for this channel.")
        print(f"Register this redirect URI in Google Cloud Console: {settings.OAUTH_REDIRECT_URI}")
        return 1

    if "installed" not in client_config:
        print("ERROR: unrecognized OAuth client JSON -- expected an 'installed' or 'web' key.")
        return 1

    print(f"Starting OAuth flow for channel slug: {slug}")
    creds = run_cli_oauth_flow(slug)
    token_path = get_token_path(slug)
    print(f"Saved credentials to {token_path}")

    # Keep the local database flag in sync when the channel already exists.
    try:
        from app.database import SessionLocal  # noqa: E402
        from app.models import Channel  # noqa: E402

        db = SessionLocal()
        channel = db.query(Channel).filter(Channel.slug == slug).one_or_none()
        if channel:
            channel.is_authenticated = True
            channel.token_file_path = str(token_path)
            db.commit()
            print(f"Database channel #{channel.id} marked as connected.")
        else:
            print("No matching channel row yet - create it in the UI and it will pick up this token.")
        db.close()
    except Exception as exc:  # pragma: no cover - best effort only
        print(f"Note: could not update database flag ({exc}). Token file is still valid.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
