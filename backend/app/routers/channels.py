from __future__ import annotations

import asyncio
import json
import re
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db, record_quota_usage
from app.models import Channel
from app.schemas import (
    ChannelCreate,
    ChannelOut,
    ChannelUpdate,
    CredentialStatusOut,
)
from app.services import youtube_auth
from app.services.youtube_auth import TokenExpiredError
from app.services.youtube_stats import sync_channel_identity

router = APIRouter(prefix="/api/channels", tags=["channels"])


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug[:70] or "channel"


def _get_channel(db: Session, channel_id: int) -> Channel:
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


def _validate_time(value: str, field: str) -> None:
    try:
        datetime.strptime(value, "%H:%M")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"{field} must be HH:MM") from exc


def _validate_timezone(value: str) -> None:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Unknown timezone: {value}") from exc


def _sync_token_flags(db: Session, channels: list[Channel]) -> None:
    """Keep the DB flag honest if a token file was deleted outside the app."""
    changed = False
    for channel in channels:
        try:
            token_path = youtube_auth.get_token_path(channel.slug)
            actually_connected = bool(channel.is_authenticated and token_path.exists())
        except ValueError:
            actually_connected = False
        if actually_connected != channel.is_authenticated:
            channel.is_authenticated = actually_connected
            changed = True
    if changed:
        db.commit()


@router.get("/credentials/status", response_model=CredentialStatusOut)
def credential_status(db: Session = Depends(get_db)):
    connected = db.scalar(
        select(func.count(Channel.id)).where(Channel.is_authenticated.is_(True))
    ) or 0
    present = settings.CLIENT_SECRETS_FILE.exists()
    client_type: str | None = None
    if present:
        try:
            config = json.loads(
                settings.CLIENT_SECRETS_FILE.read_text(encoding="utf-8-sig")
            )
            if "web" in config:
                client_type = "web"
            elif "installed" in config:
                client_type = "installed"
        except (OSError, json.JSONDecodeError):
            client_type = None
    return CredentialStatusOut(
        client_secrets_present=present,
        client_secrets_path=str(settings.CLIENT_SECRETS_FILE),
        client_type=client_type,
        oauth_redirect_uri=settings.OAUTH_REDIRECT_URI,
        connected_channels=connected,
    )


@router.get("/oauth/start")
def oauth_start(channel_id: int, db: Session = Depends(get_db)):
    """Begin the web OAuth flow for one channel. Returns the URL to open."""
    channel = _get_channel(db, channel_id)
    if not settings.CLIENT_SECRETS_FILE.exists():
        raise HTTPException(
            status_code=400,
            detail=f"Missing {settings.CLIENT_SECRETS_FILE}. Download OAuth client JSON into credentials/ first.",
        )
    state = secrets.token_urlsafe(24)
    flow = youtube_auth.build_web_oauth_flow(state)
    authorization_url, _ = flow.authorization_url(
        prompt="consent", access_type="offline", include_granted_scopes="true"
    )
    youtube_auth.save_oauth_state(
        state,
        channel.id,
        getattr(flow, "code_verifier", None) or "",
    )
    return {"authorization_url": authorization_url, "state": state}


@router.get("/oauth/callback")
async def oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    """Google redirects here. Persist the token off-loop, then return to the UI."""
    if error or not code or not state:
        return RedirectResponse(
            url=f"{settings.FRONTEND_URL}/channels?oauth=denied",
            status_code=status.HTTP_302_FOUND,
        )

    handshake = youtube_auth.pop_oauth_state(state)
    if handshake is None:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state.")

    channel_id = int(handshake["channel_id"])
    db = SessionLocal()
    try:
        channel = _get_channel(db, channel_id)
        channel_slug = channel.slug
    finally:
        db.close()

    def _exchange_token():
        flow = youtube_auth.build_web_oauth_flow(state)
        saved_verifier = handshake.get("code_verifier")
        if saved_verifier:
            flow.code_verifier = saved_verifier
        flow.fetch_token(code=code)
        return flow.credentials

    try:
        creds = await asyncio.to_thread(_exchange_token)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"OAuth token exchange failed: {exc}") from exc

    token_path = youtube_auth.save_token_json(channel_slug, creds)

    db = SessionLocal()
    try:
        channel = _get_channel(db, channel_id)
        channel.token_file_path = str(token_path)
        channel.is_authenticated = True
        db.commit()
    finally:
        db.close()

    # Best effort identity sync — runs off the event loop without holding DB locks.
    try:
        identity = await asyncio.to_thread(sync_channel_identity, channel_slug)
        db = SessionLocal()
        try:
            channel = _get_channel(db, channel_id)
            channel.youtube_channel_id = identity["youtube_channel_id"]
            db.commit()
            record_quota_usage(db, general=1)  # channels.list
        finally:
            db.close()
    except Exception:
        pass

    return RedirectResponse(
        url=f"{settings.FRONTEND_URL}/channels?oauth=connected&channel={channel_id}",
        status_code=status.HTTP_302_FOUND,
    )


@router.post("/{channel_id}/disconnect")
def disconnect_channel(channel_id: int, db: Session = Depends(get_db)):
    channel = _get_channel(db, channel_id)
    try:
        token_path = youtube_auth.get_token_path(channel.slug)
        if token_path.exists():
            token_path.unlink()
    except ValueError:
        pass
    channel.is_authenticated = False
    channel.token_file_path = None
    db.commit()
    return {"ok": True, "message": f"{channel.name} disconnected."}


@router.post("/{channel_id}/sync-identity")
async def sync_identity(channel_id: int):
    db = SessionLocal()
    try:
        channel = _get_channel(db, channel_id)
        if not channel.is_authenticated:
            raise HTTPException(status_code=400, detail="Connect this channel before syncing.")
        slug = channel.slug
    finally:
        db.close()

    try:
        identity = await asyncio.to_thread(sync_channel_identity, slug)
    except TokenExpiredError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    db = SessionLocal()
    try:
        channel = _get_channel(db, channel_id)
        channel.youtube_channel_id = identity["youtube_channel_id"]
        db.commit()
        record_quota_usage(db, general=1)  # channels.list
    finally:
        db.close()
    return {"ok": True, "identity": identity}


@router.get("", response_model=list[ChannelOut])
def list_channels(db: Session = Depends(get_db)):
    channels = db.scalars(select(Channel).order_by(Channel.id)).all()
    _sync_token_flags(db, list(channels))
    return channels


@router.post("", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
def create_channel(payload: ChannelCreate, db: Session = Depends(get_db)):
    base_slug = _slugify(payload.slug or payload.name)
    slug = base_slug
    suffix = 2
    while db.scalar(select(Channel.id).where(Channel.slug == slug)) is not None:
        slug = f"{base_slug}-{suffix}"
        suffix += 1

    _validate_time(payload.slot_1_time, "slot_1_time")
    _validate_time(payload.slot_2_time, "slot_2_time")
    _validate_timezone(payload.timezone)

    channel = Channel(
        name=payload.name.strip(),
        slug=slug,
        niche_category=payload.niche_category,
        youtube_channel_id=payload.youtube_channel_id,
        target_daily_uploads=payload.target_daily_uploads,
        slot_1_time=payload.slot_1_time,
        slot_2_time=payload.slot_2_time,
        timezone=payload.timezone,
        gemini_rulebook=payload.gemini_rulebook,
    )
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return channel


@router.get("/{channel_id}", response_model=ChannelOut)
def get_channel(channel_id: int, db: Session = Depends(get_db)):
    return _get_channel(db, channel_id)


@router.patch("/{channel_id}", response_model=ChannelOut)
def update_channel(channel_id: int, payload: ChannelUpdate, db: Session = Depends(get_db)):
    channel = _get_channel(db, channel_id)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        if key in ("slot_1_time", "slot_2_time") and value is not None:
            _validate_time(value, key)
        if key == "timezone" and value is not None:
            _validate_timezone(value)
        setattr(channel, key, value)
    db.commit()
    db.refresh(channel)
    return channel


@router.delete("/{channel_id}")
def delete_channel(channel_id: int, db: Session = Depends(get_db)):
    channel = _get_channel(db, channel_id)
    try:
        token_path = youtube_auth.get_token_path(channel.slug)
        if token_path.exists():
            token_path.unlink()
    except ValueError:
        pass
    db.delete(channel)
    db.commit()
    return {"ok": True, "message": f"{channel.name} deleted."}
