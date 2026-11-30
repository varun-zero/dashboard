"""Hashtag + Multi-Filter Viral YouTube Shorts Discovery Engine (0 YouTube API quota units).

Two-stage non-blocking architecture:
  Stage 1: Fast flat extraction via yt-dlp (`extract_flat="in_playlist"`) across
           YouTube hashtag Shorts feeds, filtered Shorts search URLs, or creator /shorts tabs.
  Stage 2: Bounded ThreadPoolExecutor metadata hydration with strict geometry (9:16),
           recency (`max_age_days`), view floor (`min_views`), duration band, and velocity ranking.
"""
from __future__ import annotations

import base64
import json
import re
import statistics
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote_plus, urlparse

import yt_dlp
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import OutlierLead
from app.schemas import ScanJobOut, ScanRequest

UTC = timezone.utc

ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "music.youtube.com",
}

UPLOAD_WINDOW_DAYS: dict[str, int | None] = {
    "24h": 1,
    "7d": 7,
    "30d": 30,
    "90d": 90,
    "any": None,
}

_HASHTAG_RE = re.compile(r"#([A-Za-z0-9_]{2,40})")
_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
_YT_ID_PATTERNS = (
    re.compile(r"/shorts/([A-Za-z0-9_-]{11})"),
    re.compile(r"[?&]v=([A-Za-z0-9_-]{11})"),
    re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})"),
    re.compile(r"/embed/([A-Za-z0-9_-]{11})"),
)
_HANDLE_RE = re.compile(r"^[A-Za-z0-9._-]{2,64}$")
_LOCALE_RE = re.compile(r"^[A-Za-z]{2}$")

# Non-Latin Unicode blocks (Devanagari, Indic, Arabic, Cyrillic, CJK, Kana, Hangul, Thai, Hebrew, Greek, etc.)
_NON_LATIN_SCRIPT_RE = re.compile(
    r"[\u0370-\u03FF"  # Greek
    r"\u0400-\u052F"   # Cyrillic
    r"\u0590-\u05FF"   # Hebrew
    r"\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF"  # Arabic
    r"\u0900-\u0D7F"   # Devanagari + Indic scripts
    r"\u0E00-\u0E7F"   # Thai
    r"\u1100-\u11FF\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF]"  # CJK / Kana / Hangul
)

# High-confidence Hinglish / regional / non-Tier-1 spam tokens (matched case-insensitively)
_REGIONAL_SPAM_RE = re.compile(
    r"(?:"
    r"\bke\s+sath\b|\baur\b|\bbollywood\b|\bdoraemon\b|\bnobita\b|"
    r"voiceoverby|bacchamatbolna|harshbeniwal|wkwkproject|\bwhatsapp\s+status\b|"
    r"\bkaise\b|\bkyun\b|\bnahi\b|\bbhai\b|\bshayar[i]?\b|\btollywood\b|"
    r"\bcuma\b|\bdoang\b|\bkaget\b|\bbagaikan\b|\bbanget\b|\bngakak\b|\btrollface\b"
    r")",
    re.IGNORECASE,
)

_PODCAST_HASHTAGS = {"podcast", "podcastclips", "podcasts", "podcastclip"}

_SPAM_HIJACK_TAGS = {
    "shortsfeed",
    "shortvideo",
    "viralshorts",
    "viral",
    "trending",
    "trendingshorts",
    "ytshorts",
    "fyp",
    "funny",
    "comedy",
    "cartoon",
    "memes",
    "trollface",
    "troll",
    "edit",
    "edits",
    "sigma",
    "attitudestatus",
    "wkwkproject",
}

# Canonical active YouTube /shorts handles when friendly creator handles 404 or lack a /shorts tab.
KNOWN_SHORTS_HANDLE_ALIASES: dict[str, str] = {
    "@flagrant": "@OfficialFlagrant",
    "@chriswilliamson": "@ChrisWillx",
    "@diaryofaceo": "@TheDiaryOfACEO",
    "@mattwolfe": "@mreflow",
}

_PODCAST_SIGNAL_RE = re.compile(
    r"\b(?:"
    r"podcast|podcasts|interview|interviews|episode|ep\s*#?\d+|host|guest|"
    r"clips?|debate|debates|conversation|talk\s+show|talks|"
    r"rogan|jre|theo\s*von|flagrant|schulz|williamson|modern\s*wisdom|"
    r"diary\s+of\s+a\s+ceo|doac|bartlett|lex\s*fridman|impaulsive|logan\s*paul|"
    r"huberman|shawn\s*ryan|patrick\s*bet|pbd|valuetainment|all-in|all\s+in\s+pod|"
    r"comedian|founder|ceo|billionaire|psychologist|neuroscientist|author|professor|"
    r"mic|studio|asked|explains|reveals|admits|breaks\s+down"
    r")\b",
    re.IGNORECASE,
)

YDL_SOCKET_TIMEOUT = 15
MAX_HYDRATE_WORKERS = 4
MAX_STAGE1_CANDIDATES = 120
WATCHLIST_SHORTS_PER_HANDLE = 30


# ---------------------------------------------------------- normalization ---

def normalize_url(url: str | None) -> str:
    return (url or "").strip().rstrip("/")


def validate_youtube_url(url: str) -> str:
    """Restrict user-supplied URLs to HTTP(S) YouTube hosts (SSRF protection)."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError("URL cannot be empty.")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("Only http:// and https:// YouTube URLs are allowed.")
    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in ALLOWED_YOUTUBE_HOSTS:
        raise ValueError(
            f"Unsupported host '{host or 'unknown'}'. Only youtube.com and youtu.be URLs are allowed."
        )
    return cleaned


def extract_video_id(url: str | None, fallback_id: str | None = None) -> str:
    candidate = (fallback_id or "").strip()
    if candidate and _VIDEO_ID_RE.match(candidate):
        return candidate
    if url:
        for pat in _YT_ID_PATTERNS:
            m = pat.search(url)
            if m:
                return m.group(1)
    return ""


def normalize_hashtag(raw: str) -> str:
    cleaned = (raw or "").strip().lstrip("#").lower()
    cleaned = re.sub(r"[^a-z0-9_]", "", cleaned)
    return cleaned[:40]


def normalize_hashtags(items: list[str] | None) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in items or []:
        for part in re.split(r"[\s,]+", raw or ""):
            tag = normalize_hashtag(part)
            if tag and len(tag) >= 2 and tag not in seen:
                seen.add(tag)
                result.append(tag)
    return result


def normalize_handle(raw: str) -> tuple[str, str]:
    """Return (display_handle, shorts_tab_url) for a creator @handle or YouTube URL."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("Creator handle cannot be empty.")

    if text.startswith("http://") or text.startswith("https://"):
        validated = validate_youtube_url(text)
        parsed = urlparse(validated)
        path = parsed.path.rstrip("/")
        m_handle = re.search(r"/@([A-Za-z0-9._-]{2,64})", path)
        if m_handle:
            handle = m_handle.group(1)
            return f"@{handle}", f"https://www.youtube.com/@{handle}/shorts"
        m_chan = re.search(r"/channel/(UC[A-Za-z0-9_-]{10,40})", path)
        if m_chan:
            cid = m_chan.group(1)
            return cid, f"https://www.youtube.com/channel/{cid}/shorts"
        raise ValueError(f"Could not extract a creator @handle or channel ID from '{raw}'.")

    handle = text.lstrip("@").strip().strip("/")
    if not _HANDLE_RE.match(handle):
        raise ValueError(f"Invalid YouTube handle: '{raw}'. Use letters, digits, '.', '_' or '-'.")
    return f"@{handle}", f"https://www.youtube.com/@{handle}/shorts"


def extract_hashtags_from_text(*texts: str | None) -> list[str]:
    seen: set[str] = set()
    tags: list[str] = []
    for block in texts:
        if not block:
            continue
        for match in _HASHTAG_RE.findall(block):
            tag = normalize_hashtag(match)
            if tag and tag not in seen:
                seen.add(tag)
                tags.append(tag)
    return tags[:20]


def resolve_max_age_days(upload_window: str, max_age_days: int | None) -> int | None:
    if upload_window == "custom":
        return max_age_days
    if max_age_days is not None and upload_window not in UPLOAD_WINDOW_DAYS:
        return max_age_days
    if max_age_days is not None:
        return max_age_days
    return UPLOAD_WINDOW_DAYS.get(upload_window, 30)


def build_youtube_search_sp(max_age_days: int | None, shorts_only: bool = True) -> str:
    """Build YouTube's protobuf `sp` search filter token (upload window + video + <4min)."""
    inner = bytearray()
    if max_age_days is not None:
        if max_age_days <= 1:
            date_code = 2  # Today
        elif max_age_days <= 7:
            date_code = 3  # This week
        elif max_age_days <= 31:
            date_code = 4  # This month
        else:
            date_code = 5  # This year
        inner.extend([0x08, date_code])
    # Field 2: type = video (1)
    inner.extend([0x10, 0x01])
    if shorts_only:
        # Field 3: duration = under 4 minutes (1)
        inner.extend([0x18, 0x01])
    outer = bytes([0x12, len(inner)]) + bytes(inner)
    return base64.b64encode(outer).decode("ascii")


def normalize_locale(locale: str | None) -> str:
    cleaned = (locale or "US").strip().upper()
    if _LOCALE_RE.match(cleaned):
        return cleaned
    return "US"


def build_youtube_hashtag_shorts_url(
    tag: str,
    *,
    locale: str = "US",
    english_only: bool = True,
) -> str:
    gl = normalize_locale(locale)
    base = f"https://www.youtube.com/hashtag/{tag}/shorts"
    if english_only:
        return f"{base}?gl={gl}&hl=en"
    return f"{base}?gl={gl}"


def build_youtube_search_url(
    query: str,
    max_age_days: int | None,
    shorts_only: bool = True,
    *,
    locale: str = "US",
    english_only: bool = True,
) -> str:
    sp = build_youtube_search_sp(max_age_days, shorts_only=shorts_only)
    search_q = query.strip()
    if shorts_only and "#shorts" not in search_q.lower() and "shorts" not in search_q.lower():
        search_q = f"{search_q} #shorts"
    gl = normalize_locale(locale)
    hl_param = "&hl=en" if english_only else ""
    return (
        f"https://www.youtube.com/results?search_query={quote_plus(search_q)}"
        f"&sp={quote_plus(sp)}&gl={gl}{hl_param}"
    )


# ------------------------------------------------------- pure filter math ---

def parse_upload_date(
    upload_date_raw: str | None,
    timestamp_raw: int | float | None = None,
) -> datetime | None:
    if timestamp_raw:
        try:
            return datetime.fromtimestamp(float(timestamp_raw), tz=UTC)
        except (ValueError, TypeError, OSError):
            pass
    raw = (upload_date_raw or "").strip()
    if not raw:
        return None
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw[:10], fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def is_genuine_short(
    url: str | None,
    width: int,
    height: int,
    duration_sec: int,
) -> bool:
    """True when the item is <=180s and either vertical (height > width) or a /shorts/ URL without landscape geometry."""
    if duration_sec <= 0 or duration_sec > 180:
        return False
    # Explicit geometry always takes precedence when both dimensions are known.
    if width > 0 and height > 0:
        return height > width
    url_lower = (url or "").lower()
    return "/shorts/" in url_lower


def matches_duration_band(duration_sec: int, duration_band: str) -> bool:
    if duration_sec <= 0:
        return False
    if duration_band == "sweet_spot":
        return 20 <= duration_sec <= 60
    if duration_band == "ultra_short":
        return 1 <= duration_sec <= 25
    # any_short
    return 1 <= duration_sec <= 180


def _pick_thumbnail(entry: dict[str, Any], video_id: str) -> str:
    thumb = entry.get("thumbnail")
    if isinstance(thumb, str) and thumb.startswith(("http://", "https://")):
        return thumb[:500]
    thumbs = entry.get("thumbnails")
    if isinstance(thumbs, list):
        for item in reversed(thumbs):
            url = item.get("url") if isinstance(item, dict) else None
            if isinstance(url, str) and url.startswith(("http://", "https://")):
                return url[:500]
    if video_id:
        return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    return ""


def _resolve_dimensions(entry: dict[str, Any]) -> tuple[int, int]:
    width = int(entry.get("width") or 0)
    height = int(entry.get("height") or 0)
    if width > 0 and height > 0:
        return width, height
    formats = entry.get("formats")
    if isinstance(formats, list):
        best_area = 0
        for fmt in formats:
            if not isinstance(fmt, dict):
                continue
            vcodec = fmt.get("vcodec")
            if vcodec == "none":
                continue
            fw = int(fmt.get("width") or 0)
            fh = int(fmt.get("height") or 0)
            if fw > 0 and fh > 0 and fw * fh >= best_area:
                best_area = fw * fh
                width, height = fw, fh
    return width, height


def normalize_ydl_entry(
    entry: dict[str, Any],
    *,
    source_mode: str,
    matched_hashtags: list[str] | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Convert raw yt-dlp metadata dict into our canonical lead dictionary."""
    now = now_utc or datetime.now(UTC)
    raw_url = str(entry.get("webpage_url") or entry.get("original_url") or entry.get("url") or "")
    video_id = extract_video_id(raw_url, str(entry.get("id") or ""))
    width, height = _resolve_dimensions(entry)
    duration = int(round(float(entry.get("duration") or 0)))
    views = int(entry.get("view_count") or 0)
    subs = int(entry.get("channel_follower_count") or 0)
    title = str(entry.get("title") or "Untitled").strip()[:300]
    description = str(entry.get("description") or "")[:2000]
    creator = str(entry.get("uploader") or entry.get("channel") or entry.get("creator") or "").strip()[:120]

    # Canonicalize URL cleanly.
    is_short = is_genuine_short(raw_url, width, height, duration)
    if video_id and (is_short or "/shorts/" in raw_url.lower()):
        canonical_url = f"https://www.youtube.com/shorts/{video_id}"
    elif video_id and not raw_url.startswith("http"):
        canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    else:
        canonical_url = normalize_url(raw_url)

    published_dt = parse_upload_date(entry.get("upload_date"), entry.get("timestamp"))
    upload_date_iso = published_dt.strftime("%Y-%m-%d") if published_dt else ""
    age_days: float | None = None
    if published_dt is not None:
        age_days = max(0.0, (now - published_dt).total_seconds() / 86400.0)
    views_per_day = round(views / max(age_days, 1.0), 1) if age_days is not None else 0.0

    extracted_tags = extract_hashtags_from_text(title, description)
    merged_tags: list[str] = []
    seen_tags: set[str] = set()
    for tag in [*(matched_hashtags or []), *extracted_tags]:
        norm = normalize_hashtag(tag)
        if norm and norm not in seen_tags:
            seen_tags.add(norm)
            merged_tags.append(norm)

    language = str(entry.get("language") or "").strip().lower()
    raw_yt_tags = entry.get("tags")
    yt_tags = (
        [normalize_hashtag(str(t)) for t in raw_yt_tags if normalize_hashtag(str(t))][:30]
        if isinstance(raw_yt_tags, list)
        else []
    )

    return {
        "platform": "youtube_shorts",
        "source_url": canonical_url,
        "video_id": video_id,
        "source_title": title,
        "creator_name": creator,
        "creator_subscribers": subs,
        "views": views,
        "views_per_day": views_per_day,
        "duration_sec": duration,
        "upload_date": upload_date_iso,
        "age_days": age_days,
        "hashtags": merged_tags[:16],
        "hashtags_json": json.dumps(merged_tags[:16], ensure_ascii=False),
        "source_mode": source_mode,
        "thumbnail_url": _pick_thumbnail(entry, video_id),
        "is_short": is_short,
        "width": width,
        "height": height,
        "description": description,
        "language": language,
        "yt_tags": yt_tags,
        "creator_key": str(entry.get("_creator_key") or "").lower(),
    }


def has_non_latin_script(text: str | None) -> bool:
    return bool(text and _NON_LATIN_SCRIPT_RE.search(text))


def has_regional_spam_tokens(text: str | None) -> bool:
    return bool(text and _REGIONAL_SPAM_RE.search(text))


def is_non_english_candidate(item: dict[str, Any]) -> bool:
    """Return True when metadata, title script, or high-confidence Hinglish/regional tokens indicate non-English."""
    lang = str(item.get("language") or "").strip().lower()
    if lang and not lang.startswith("en"):
        return True

    title = str(item.get("source_title") or "")
    creator = str(item.get("creator_name") or "")
    if has_non_latin_script(title):
        return True
    if has_regional_spam_tokens(title) or has_regional_spam_tokens(creator):
        return True
    return False


def is_podcast_hashtag_spam_hijack(
    item: dict[str, Any],
    *,
    source_mode: str = "",
    queried_hashtags: list[str] | None = None,
) -> bool:
    """Reject obvious viral hashtag-hijack spam when scanning podcast hashtags."""
    effective_mode = (source_mode or str(item.get("source_mode") or "")).lower()
    if effective_mode != "hashtag":
        return False

    q_tags = {normalize_hashtag(t) for t in (queried_hashtags or []) if t}
    item_tags = {normalize_hashtag(t) for t in (item.get("hashtags") or []) if t}
    item_yt_tags = {normalize_hashtag(t) for t in (item.get("yt_tags") or []) if t}
    all_tags = item_tags | item_yt_tags

    scanning_podcast = bool(q_tags & _PODCAST_HASHTAGS) or (
        not q_tags and bool(item_tags & _PODCAST_HASHTAGS)
    )
    if not scanning_podcast:
        return False

    # Classic Shorts hashtag hijack signature: #shortsfeed + #viral / #shortvideo,
    # or >= 3 generic viral/meme spam tags stuffed into a non-podcast clip.
    has_classic_hijack = "shortsfeed" in all_tags and (
        "viral" in all_tags or "shortvideo" in all_tags or "viralshorts" in all_tags
    )
    spam_tag_hits = len(all_tags & _SPAM_HIJACK_TAGS)
    if not has_classic_hijack and spam_tag_hits < 3:
        return False

    # Strip #hashtags from title & description before checking for real podcast/interview signal
    # so stuffed tags like "#podcast #shortsfeed #viral #shortvideo" don't spoof genuine signal.
    title_clean = _HASHTAG_RE.sub(" ", str(item.get("source_title") or ""))
    desc_clean = _HASHTAG_RE.sub(" ", str(item.get("description") or ""))
    creator = str(item.get("creator_name") or "")
    signal_corpus = f"{title_clean} {creator} {desc_clean}"

    return not bool(_PODCAST_SIGNAL_RE.search(signal_corpus))


def evaluate_and_rank_candidates(
    candidates: list[dict[str, Any]],
    *,
    shorts_only: bool = True,
    max_age_days: int | None = 30,
    min_views: int = 50000,
    min_ratio: float = 2.0,
    duration_band: str = "sweet_spot",
    sort_by: str = "velocity",
    exclude_terms: list[str] | None = None,
    max_results: int = 20,
    creator_medians: dict[str, float] | None = None,
    english_only: bool = True,
    source_mode: str = "",
    queried_hashtags: list[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Apply strict Shorts geometry, language/spam, recency, view-floor, duration, and ratio filters and rank."""
    rejected: dict[str, int] = {
        "non_short": 0,
        "non_english": 0,
        "spam_hijack": 0,
        "too_old": 0,
        "low_views": 0,
        "duration_band": 0,
        "excluded_term": 0,
        "low_ratio": 0,
        "invalid": 0,
    }
    cleaned_excludes = [t.strip().lower() for t in (exclude_terms or []) if t and t.strip()]

    # Compute scan-cohort median views as a grounded fallback when creator subs are missing.
    valid_view_counts = [int(c.get("views") or 0) for c in candidates if int(c.get("views") or 0) > 0]
    cohort_median = float(statistics.median(valid_view_counts)) if valid_view_counts else 10000.0
    medians = creator_medians or {}

    survivors: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for item in candidates:
        vid = item.get("video_id") or item.get("source_url")
        if not vid or not item.get("source_url"):
            rejected["invalid"] += 1
            continue
        if vid in seen_ids:
            continue
        seen_ids.add(vid)

        duration = int(item.get("duration_sec") or 0)
        width = int(item.get("width") or 0)
        height = int(item.get("height") or 0)
        views = int(item.get("views") or 0)
        age_days = item.get("age_days")
        is_short = bool(item.get("is_short"))

        # 1. Strict 9:16 Shorts geometry check
        if shorts_only:
            if not is_short or (width > 0 and height > 0 and width >= height) or duration <= 0 or duration > 180:
                rejected["non_short"] += 1
                continue

        # 2. Strict Tier-1 English & anti-regional-spam filter
        if english_only and is_non_english_candidate(item):
            rejected["non_english"] += 1
            continue

        # 3. Anti-hashtag-hijack spam filter (e.g. #podcast + #shortsfeed + #viral spam)
        if is_podcast_hashtag_spam_hijack(
            item,
            source_mode=source_mode,
            queried_hashtags=queried_hashtags,
        ):
            rejected["spam_hijack"] += 1
            continue

        # 4. Duration band
        if not matches_duration_band(duration, duration_band):
            rejected["duration_band"] += 1
            continue

        # 5. Strict recency / max_age_days check
        if max_age_days is not None:
            if age_days is None or age_days > float(max_age_days):
                rejected["too_old"] += 1
                continue

        # 6. Minimum view floor
        if views < min_views:
            rejected["low_views"] += 1
            continue

        # 7. Exclude terms
        if cleaned_excludes:
            haystack = " ".join([
                str(item.get("source_title") or ""),
                str(item.get("creator_name") or ""),
                " ".join(item.get("hashtags") or []),
            ]).lower()
            if any(term in haystack for term in cleaned_excludes):
                rejected["excluded_term"] += 1
                continue

        # 8. Outlier ratio (creator median -> creator subs -> cohort median)
        creator_key = str(item.get("creator_key") or "").lower()
        subs = int(item.get("creator_subscribers") or 0)
        if creator_key and creator_key in medians and medians[creator_key] > 0:
            baseline = max(medians[creator_key], 100.0)
        elif subs > 0:
            baseline = float(max(subs, 100))
        else:
            baseline = max(cohort_median, 1000.0)
        ratio = round(views / baseline, 2)
        if ratio < min_ratio:
            rejected["low_ratio"] += 1
            continue

        enriched = dict(item)
        enriched["outlier_ratio"] = ratio
        survivors.append(enriched)

    if sort_by == "outlier_ratio":
        survivors.sort(key=lambda x: (x["outlier_ratio"], x["views_per_day"], x["views"]), reverse=True)
    elif sort_by == "views":
        survivors.sort(key=lambda x: (x["views"], x["views_per_day"]), reverse=True)
    elif sort_by == "newest":
        survivors.sort(key=lambda x: (x.get("upload_date") or "", x["views_per_day"]), reverse=True)
    else:
        # velocity (views_per_day desc) — default
        survivors.sort(key=lambda x: (x["views_per_day"], x["outlier_ratio"], x["views"]), reverse=True)

    return survivors[:max_results], {k: v for k, v in rejected.items() if v > 0}


# ------------------------------------------------------- yt-dlp execution ---

def _base_ydl_opts(
    *,
    flat: bool = False,
    playlist_end: int | None = None,
    locale: str = "US",
    english_only: bool = True,
) -> dict[str, Any]:
    gl = normalize_locale(locale)
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "ignoreerrors": True,
        "socket_timeout": YDL_SOCKET_TIMEOUT,
        "retries": 1,
        "extractor_retries": 1,
        "noplaylist": False,
        "http_headers": {
            "Accept-Language": "en-US,en;q=0.9",
            "Cookie": f"PREF=hl=en&gl={gl}&f6=40000000",
        },
        "extractor_args": {
            "youtube": {
                "lang": ["en"],
            }
        },
    }
    if not english_only:
        opts["http_headers"] = {
            "Accept-Language": f"en-{gl},en;q=0.8",
            "Cookie": f"PREF=gl={gl}&f6=40000000",
        }
        opts.pop("extractor_args", None)
    if flat:
        opts["extract_flat"] = "in_playlist"
    if playlist_end is not None:
        opts["playlistend"] = playlist_end
    return opts


def _extract_flat_entries(
    target_url: str,
    limit: int,
    *,
    locale: str = "US",
    english_only: bool = True,
) -> list[dict[str, Any]]:
    opts = _base_ydl_opts(
        flat=True,
        playlist_end=limit,
        locale=locale,
        english_only=english_only,
    )
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target_url, download=False)
    except Exception:
        return []
    if not info:
        return []
    entries = info.get("entries")
    if not entries:
        return [info] if info.get("id") else []
    results: list[dict[str, Any]] = []
    for entry in entries:
        if not entry:
            continue
        # Handle nested tabs/playlists occasionally returned by YouTube channel/hashtag pages.
        if entry.get("_type") == "playlist" and entry.get("entries"):
            for sub in entry["entries"]:
                if sub:
                    results.append(sub)
        else:
            results.append(entry)
        if len(results) >= limit:
            break
    return results


def _hydrate_single_candidate(
    url: str,
    *,
    locale: str = "US",
    english_only: bool = True,
) -> dict[str, Any] | None:
    opts = _base_ydl_opts(flat=False, locale=locale, english_only=english_only)
    opts["noplaylist"] = True
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        if info and info.get("entries"):
            info = next((e for e in info["entries"] if e), None)
        return info
    except Exception:
        return None


def _maybe_save_subtitles(url: str, video_id: str) -> str:
    """Best-effort reference subtitle pull into storage/raw_leads. Zero API quota."""
    if not video_id or not _VIDEO_ID_RE.match(video_id):
        return ""
    try:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "ignoreerrors": True,
            "socket_timeout": YDL_SOCKET_TIMEOUT,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": ["en", "en-US", "en-orig"],
            "subtitlesformat": "vtt",
            "paths": {"home": str(settings.STORAGE_RAW_DIR)},
            "outtmpl": {"subtitle": f"{video_id}.%(ext)s"},
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
        candidates = sorted(settings.STORAGE_RAW_DIR.glob(f"{video_id}*.vtt"))
        if candidates:
            resolved = candidates[0].resolve()
            if resolved.is_relative_to(settings.STORAGE_RAW_DIR.resolve()):
                text = resolved.read_text(encoding="utf-8", errors="ignore")[:5000]
                return f"[auto subtitle: {resolved.name}]\n{text}"
    except Exception:
        pass
    return ""


def inspect_single_youtube_url(url: str, *, fetch_subtitles: bool = True) -> dict[str, Any]:
    """Inspect a single validated YouTube URL (0 API quota units)."""
    validated = validate_youtube_url(url)
    opts = _base_ydl_opts(flat=False)
    opts["ignoreerrors"] = False
    opts["noplaylist"] = True
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(validated, download=False)
    except Exception as exc:
        raise RuntimeError(f"Could not inspect URL: {exc}") from exc

    if info and info.get("entries"):
        info = next((e for e in info["entries"] if e), None)
    if not info:
        raise ValueError("No video metadata found at that URL.")

    lead = normalize_ydl_entry(info, source_mode="url")
    subs = int(lead.get("creator_subscribers") or 0)
    views = int(lead.get("views") or 0)
    lead["outlier_ratio"] = round(views / max(subs, 100), 2)

    sub_text = _maybe_save_subtitles(validated, lead.get("video_id", "")) if fetch_subtitles else ""
    desc = lead.get("description") or ""
    lead["transcript_or_notes"] = desc + ("\n\n" + sub_text if sub_text else "")
    return lead


def validate_scan_request(payload: ScanRequest) -> tuple[str, dict[str, Any]]:
    """Validate mode-specific inputs upfront. Never falls back silently to niche name."""
    mode = payload.source_mode
    tags = normalize_hashtags(payload.hashtags)
    max_age = resolve_max_age_days(payload.upload_window, payload.max_age_days)

    if mode == "hashtag":
        if not tags and payload.query:
            tags = normalize_hashtags([payload.query])
        if not tags:
            raise ValueError("Enter at least one hashtag (for example: #podcast or #aitools).")
        label = ", ".join(f"#{t}" for t in tags[:4]) + (f" +{len(tags) - 4}" if len(tags) > 4 else "")
        return label, {"mode": "hashtag", "hashtags": tags, "max_age_days": max_age}

    if mode == "search":
        q = (payload.query or "").strip()
        if not q and not tags:
            raise ValueError("Enter a search query (or hashtags) before running a Filtered Search scan.")
        if tags:
            suffix = " ".join(f"#{t}" for t in tags if f"#{t}" not in q.lower())
            q = f"{q} {suffix}".strip()
        return q, {"mode": "search", "query": q, "hashtags": tags, "max_age_days": max_age}

    if mode == "channel_shorts":
        raw_handles = list(payload.handles or [])
        if not raw_handles and payload.query:
            raw_handles = [p for p in re.split(r"[\s,]+", payload.query) if p.strip()]
        if not raw_handles:
            raise ValueError("Enter at least one creator @handle or YouTube channel URL (e.g. @Fireship).")
        normalized_handles: list[tuple[str, str]] = []
        seen_h: set[str] = set()
        for raw in raw_handles:
            disp, tab_url = normalize_handle(raw)
            if disp.lower() not in seen_h:
                seen_h.add(disp.lower())
                normalized_handles.append((disp, tab_url))
        label = ", ".join(h[0] for h in normalized_handles[:4]) + (
            f" +{len(normalized_handles) - 4}" if len(normalized_handles) > 4 else ""
        )
        return label, {
            "mode": "channel_shorts",
            "handles": normalized_handles,
            "hashtags": tags,
            "max_age_days": max_age,
        }

    if mode == "url":
        target_url = (payload.url or payload.query or "").strip()
        validated = validate_youtube_url(target_url)
        return validated, {"mode": "url", "url": validated, "max_age_days": max_age}

    raise ValueError(f"Unsupported source_mode: {mode}")


def _stage1_discover(
    parsed: dict[str, Any],
    payload: ScanRequest,
    existing_video_ids: set[str],
) -> tuple[list[dict[str, Any]], dict[str, float], dict[str, int]]:
    """Fast Stage 1 flat discovery + pre-filtering."""
    mode = parsed["mode"]
    max_age = parsed["max_age_days"]
    locale = normalize_locale(payload.locale)
    english_only = bool(payload.english_only)
    candidate_budget = min(MAX_STAGE1_CANDIDATES, max(24, payload.max_results * 4))
    discovered_by_id: dict[str, dict[str, Any]] = {}
    creator_medians: dict[str, float] = {}
    stage1_rejected: dict[str, int] = {
        "non_short": 0,
        "non_english": 0,
        "duration_band": 0,
        "low_views": 0,
        "excluded_term": 0,
        "low_ratio": 0,
    }

    def record_entry(entry: dict[str, Any], tag: str | None = None, creator_key: str = "") -> None:
        raw_url = str(entry.get("url") or entry.get("webpage_url") or "")
        vid = extract_video_id(raw_url, str(entry.get("id") or ""))
        if not vid:
            return
        if not raw_url.startswith("http"):
            # Preserve Shorts path when discovered from /shorts or hashtag/shorts feeds.
            if mode in ("hashtag", "channel_shorts") or payload.shorts_only:
                raw_url = f"https://www.youtube.com/shorts/{vid}"
            else:
                raw_url = f"https://www.youtube.com/watch?v={vid}"
        bucket = discovered_by_id.get(vid)
        if bucket is None:
            discovered_by_id[vid] = {
                "video_id": vid,
                "url": raw_url,
                "flat_title": str(entry.get("title") or ""),
                "flat_duration": entry.get("duration"),
                "flat_views": entry.get("view_count"),
                "matched_hashtags": [tag] if tag else [],
                "creator_key": creator_key,
            }
        else:
            if tag and tag not in bucket["matched_hashtags"]:
                bucket["matched_hashtags"].append(tag)
            if creator_key and not bucket["creator_key"]:
                bucket["creator_key"] = creator_key

    if mode == "hashtag":
        tags: list[str] = parsed["hashtags"]
        per_tag = max(16, candidate_budget // max(len(tags), 1))
        for tag in tags:
            feed_url = build_youtube_hashtag_shorts_url(
                tag,
                locale=locale,
                english_only=english_only,
            )
            entries = _extract_flat_entries(
                feed_url,
                per_tag,
                locale=locale,
                english_only=english_only,
            )
            # Some yt-dlp versions reject query params on /hashtag/<tag>/shorts; fall back cleanly.
            if not entries:
                entries = _extract_flat_entries(
                    f"https://www.youtube.com/hashtag/{tag}/shorts",
                    per_tag,
                    locale=locale,
                    english_only=english_only,
                )
            for e in entries:
                record_entry(e, tag=tag)
            # Sparse fallback: query YouTube Shorts-filtered search for #<tag>
            if len(entries) < max(6, per_tag // 2):
                fallback_url = build_youtube_search_url(
                    f"#{tag}",
                    max_age,
                    shorts_only=payload.shorts_only,
                    locale=locale,
                    english_only=english_only,
                )
                fb_entries = _extract_flat_entries(
                    fallback_url,
                    per_tag,
                    locale=locale,
                    english_only=english_only,
                )
                if not fb_entries:
                    fb_entries = _extract_flat_entries(
                        f"ytsearch{per_tag}:#{tag} #shorts",
                        per_tag,
                        locale=locale,
                        english_only=english_only,
                    )
                for e in fb_entries:
                    record_entry(e, tag=tag)

    elif mode == "search":
        query: str = parsed["query"]
        search_url = build_youtube_search_url(
            query,
            max_age,
            shorts_only=payload.shorts_only,
            locale=locale,
            english_only=english_only,
        )
        entries = _extract_flat_entries(
            search_url,
            candidate_budget,
            locale=locale,
            english_only=english_only,
        )
        if len(entries) < 4:
            # Fallback to ytsearch if YouTube results URL layout returns sparse entries.
            entries.extend(
                _extract_flat_entries(
                    f"ytsearch{min(candidate_budget, 40)}:{query}",
                    min(candidate_budget, 40),
                    locale=locale,
                    english_only=english_only,
                )
            )
        for e in entries:
            record_entry(e)
            for t in parsed.get("hashtags") or []:
                vid = extract_video_id(str(e.get("url") or e.get("webpage_url") or ""), str(e.get("id") or ""))
                if vid and vid in discovered_by_id and t not in discovered_by_id[vid]["matched_hashtags"]:
                    discovered_by_id[vid]["matched_hashtags"].append(t)

    elif mode == "channel_shorts":
        handles: list[tuple[str, str]] = parsed["handles"]
        per_handle = WATCHLIST_SHORTS_PER_HANDLE

        def _fetch_handle(item: tuple[str, str]) -> tuple[str, list[dict[str, Any]]]:
            display_handle, tab_url = item
            key = display_handle.lower()
            hl_part = "&hl=en" if english_only else ""
            localized_url = f"{tab_url}?gl={locale}{hl_part}"
            found_entries = _extract_flat_entries(
                localized_url,
                per_handle,
                locale=locale,
                english_only=english_only,
            )
            if not found_entries:
                found_entries = _extract_flat_entries(
                    tab_url,
                    per_handle,
                    locale=locale,
                    english_only=english_only,
                )
            # Fall back to canonical active YouTube Shorts handle if the vanity handle 404s or has <5 Shorts.
            alias = KNOWN_SHORTS_HANDLE_ALIASES.get(key)
            if alias and len(found_entries) < 5:
                alias_base = f"https://www.youtube.com/{alias}/shorts"
                alias_entries = _extract_flat_entries(
                    f"{alias_base}?gl={locale}{hl_part}",
                    per_handle,
                    locale=locale,
                    english_only=english_only,
                )
                if not alias_entries:
                    alias_entries = _extract_flat_entries(
                        alias_base,
                        per_handle,
                        locale=locale,
                        english_only=english_only,
                    )
                if len(alias_entries) > len(found_entries):
                    found_entries = alias_entries
            return key, found_entries

        if len(handles) > 1:
            with ThreadPoolExecutor(max_workers=min(MAX_HYDRATE_WORKERS, len(handles))) as pool:
                handle_batches = list(pool.map(_fetch_handle, handles))
        else:
            handle_batches = [_fetch_handle(h) for h in handles]

        for key, entries in handle_batches:
            sample_views = [
                int(e.get("view_count"))
                for e in entries
                if e.get("view_count") is not None and int(e.get("view_count") or 0) > 0
            ]
            if sample_views:
                creator_medians[key] = float(statistics.median(sample_views))
            for e in entries:
                record_entry(e, creator_key=key)

    # Pre-filter obvious Stage 1 rejects before spending Stage 2 hydration calls.
    cleaned_excludes = [t.strip().lower() for t in payload.exclude_terms if t and t.strip()]
    stage2_candidates: list[dict[str, Any]] = []
    for vid, cand in discovered_by_id.items():
        if vid in existing_video_ids:
            continue
        flat_dur = cand.get("flat_duration")
        if flat_dur is not None:
            try:
                dur_int = int(round(float(flat_dur)))
                if payload.shorts_only and dur_int > 180:
                    stage1_rejected["non_short"] += 1
                    continue
                if dur_int > 0 and not matches_duration_band(dur_int, payload.duration_band):
                    stage1_rejected["duration_band"] += 1
                    continue
            except (ValueError, TypeError):
                pass
        flat_title = str(cand.get("flat_title") or "")
        if english_only and flat_title:
            if has_non_latin_script(flat_title) or has_regional_spam_tokens(flat_title):
                stage1_rejected["non_english"] += 1
                continue
        if cleaned_excludes and flat_title:
            title_low = flat_title.lower()
            if any(term in title_low for term in cleaned_excludes):
                stage1_rejected["excluded_term"] += 1
                continue

        flat_views = cand.get("flat_views")
        est_ratio: float | None = None
        if flat_views is not None:
            try:
                fv = int(flat_views)
                if fv < payload.min_views:
                    stage1_rejected["low_views"] += 1
                    continue
                ck = str(cand.get("creator_key") or "").lower()
                if mode == "channel_shorts" and ck in creator_medians and creator_medians[ck] > 0:
                    est_ratio = fv / max(creator_medians[ck], 100.0)
                    if payload.min_ratio > 0 and est_ratio < payload.min_ratio * 0.95:
                        stage1_rejected["low_ratio"] += 1
                        continue
            except (ValueError, TypeError):
                pass
        cand["_est_ratio"] = est_ratio
        stage2_candidates.append(cand)

    # For multi-handle watchlist scans, prioritize the highest estimated outlier ratios across all handles.
    if mode == "channel_shorts":
        stage2_candidates.sort(
            key=lambda c: (
                c.get("_est_ratio") is not None,
                float(c.get("_est_ratio") or 0.0),
                int(c.get("flat_views") or 0),
            ),
            reverse=True,
        )

    stage2_queue = stage2_candidates[:candidate_budget]
    cleaned_stage1_rejected = {k: v for k, v in stage1_rejected.items() if v > 0}
    return stage2_queue, creator_medians, cleaned_stage1_rejected


def run_discovery_pipeline(
    payload: ScanRequest,
    *,
    existing_video_ids: set[str] | None = None,
    on_progress: Callable[[str, int, int, int], None] | None = None,
) -> tuple[str, list[dict[str, Any]], dict[str, int], int]:
    """Execute the full 2-stage Shorts discovery pipeline synchronously (call from worker thread).

    Returns: (label, ranked_leads, rejected_breakdown, total_checked)
    """
    label, parsed = validate_scan_request(payload)
    mode = parsed["mode"]
    max_age = parsed["max_age_days"]
    locale = normalize_locale(payload.locale)
    english_only = bool(payload.english_only)

    if mode == "url":
        if on_progress:
            on_progress("Inspecting URL", 0, 1, 0)
        lead = inspect_single_youtube_url(parsed["url"], fetch_subtitles=True)
        if on_progress:
            on_progress("Done", 1, 1, 1)
        return label, [lead], {}, 1

    if on_progress:
        on_progress(f"Discovering candidates for {label}", 0, 0, 0)

    stage2_queue, creator_medians, stage1_rejected = _stage1_discover(
        parsed, payload, existing_video_ids or set()
    )
    total_candidates = len(stage2_queue)
    if on_progress:
        on_progress(f"Hydrating metadata ({total_candidates} candidates)", 0, total_candidates, 0)

    if total_candidates == 0:
        return label, [], stage1_rejected, 0

    hydrated: list[dict[str, Any]] = []
    checked = 0
    now_utc = datetime.now(UTC)

    def worker(cand: dict[str, Any]) -> dict[str, Any] | None:
        raw = _hydrate_single_candidate(
            cand["url"],
            locale=locale,
            english_only=english_only,
        )
        if not raw:
            return None
        raw["_creator_key"] = cand.get("creator_key") or ""
        return normalize_ydl_entry(
            raw,
            source_mode=mode,
            matched_hashtags=cand.get("matched_hashtags") or [],
            now_utc=now_utc,
        )

    with ThreadPoolExecutor(max_workers=MAX_HYDRATE_WORKERS) as pool:
        futures = [pool.submit(worker, cand) for cand in stage2_queue]
        for fut in as_completed(futures):
            checked += 1
            try:
                item = fut.result()
                if item is not None:
                    hydrated.append(item)
            except Exception:
                pass
            if on_progress:
                on_progress(f"Scanning {label}", checked, total_candidates, len(hydrated))

    # If channel_shorts flat extraction didn't include view counts, compute creator median from hydrated results.
    if mode == "channel_shorts":
        by_creator: dict[str, list[int]] = {}
        for item in hydrated:
            ck = str(item.get("creator_key") or "").lower()
            if ck and int(item.get("views") or 0) > 0:
                by_creator.setdefault(ck, []).append(int(item["views"]))
        for ck, view_list in by_creator.items():
            if ck not in creator_medians and view_list:
                creator_medians[ck] = float(statistics.median(view_list))

    ranked, rejected = evaluate_and_rank_candidates(
        hydrated,
        shorts_only=payload.shorts_only,
        max_age_days=max_age,
        min_views=payload.min_views,
        min_ratio=payload.min_ratio,
        duration_band=payload.duration_band,
        sort_by=payload.sort_by,
        exclude_terms=payload.exclude_terms,
        max_results=payload.max_results,
        creator_medians=creator_medians,
        english_only=english_only,
        source_mode=mode,
        queried_hashtags=parsed.get("hashtags"),
    )

    merged_rejected = dict(rejected)
    for k, v in stage1_rejected.items():
        if v > 0:
            merged_rejected[k] = merged_rejected.get(k, 0) + v

    if on_progress:
        on_progress("Saving results", total_candidates, total_candidates, len(ranked))

    return label, ranked, merged_rejected, checked


# ------------------------------------------------------- DB upsert helper ---

def upsert_lead_record(
    db,
    channel_id: int,
    data: dict[str, Any],
    *,
    update_existing: bool = False,
) -> tuple[OutlierLead | None, bool]:
    """Insert a new OutlierLead (deduplicating by source_url OR video_id)."""
    url = normalize_url(data.get("source_url"))
    if not url or len(url) > 500:
        return None, False

    video_id = extract_video_id(url, str(data.get("video_id") or ""))
    existing = db.scalar(select(OutlierLead).where(OutlierLead.source_url == url))
    if existing is None and video_id:
        existing = db.scalar(
            select(OutlierLead).where(
                OutlierLead.video_id == video_id,
                OutlierLead.channel_id == channel_id,
            )
        )

    hashtags_json = data.get("hashtags_json")
    if not hashtags_json:
        hashtags_json = json.dumps(data.get("hashtags") or [], ensure_ascii=False)

    if existing is not None:
        if update_existing:
            existing.video_id = video_id or existing.video_id
            existing.source_title = str(data.get("source_title") or existing.source_title)[:300]
            existing.creator_name = str(data.get("creator_name") or existing.creator_name)[:120]
            existing.creator_subscribers = int(data.get("creator_subscribers") or existing.creator_subscribers)
            existing.views = int(data.get("views") or existing.views)
            existing.views_per_day = float(data.get("views_per_day") or existing.views_per_day)
            existing.outlier_ratio = float(data.get("outlier_ratio") or existing.outlier_ratio)
            existing.duration_sec = int(data.get("duration_sec") or existing.duration_sec)
            existing.upload_date = str(data.get("upload_date") or existing.upload_date)[:16]
            existing.hashtags_json = hashtags_json
            existing.thumbnail_url = str(data.get("thumbnail_url") or existing.thumbnail_url)[:500]
            existing.is_short = bool(data.get("is_short", existing.is_short))
            existing.width = int(data.get("width") or existing.width)
            existing.height = int(data.get("height") or existing.height)
            if data.get("transcript_or_notes") and not existing.transcript_or_notes:
                existing.transcript_or_notes = str(data["transcript_or_notes"])
        return existing, False

    lead = OutlierLead(
        channel_id=channel_id,
        platform=str(data.get("platform") or "youtube_shorts")[:32],
        source_url=url,
        video_id=video_id[:32],
        source_title=str(data.get("source_title") or "Untitled")[:300],
        creator_name=str(data.get("creator_name") or "")[:120],
        creator_subscribers=int(data.get("creator_subscribers") or 0),
        views=int(data.get("views") or 0),
        views_per_day=float(data.get("views_per_day") or 0.0),
        outlier_ratio=float(data.get("outlier_ratio") or 0.0),
        duration_sec=int(data.get("duration_sec") or 0),
        upload_date=str(data.get("upload_date") or "")[:16],
        hashtags_json=hashtags_json,
        source_mode=str(data.get("source_mode") or "search")[:32],
        thumbnail_url=str(data.get("thumbnail_url") or "")[:500],
        is_short=bool(data.get("is_short", True)),
        width=int(data.get("width") or 0),
        height=int(data.get("height") or 0),
        transcript_or_notes=str(data.get("transcript_or_notes") or ""),
    )
    db.add(lead)
    return lead, True


def persist_scan_results(
    channel_id: int,
    leads: list[dict[str, Any]],
    *,
    update_existing: bool = False,
) -> tuple[int, int]:
    """Commit all leads in a single short-lived SQLite transaction AFTER scraping completes."""
    db = SessionLocal()
    created = 0
    skipped = 0
    try:
        for item in leads:
            lead, is_new = upsert_lead_record(db, channel_id, item, update_existing=update_existing)
            if lead is not None and is_new:
                created += 1
            else:
                skipped += 1
        db.commit()
    finally:
        db.close()
    return created, skipped


def load_existing_video_ids(channel_id: int) -> set[str]:
    """Fetch known video_ids for quick Stage 1 deduplication in a short read transaction."""
    db = SessionLocal()
    try:
        rows = db.execute(
            select(OutlierLead.video_id, OutlierLead.source_url).where(
                OutlierLead.channel_id == channel_id
            )
        ).all()
        ids: set[str] = set()
        for vid, url in rows:
            if vid:
                ids.add(vid)
            extracted = extract_video_id(url)
            if extracted:
                ids.add(extracted)
        return ids
    finally:
        db.close()


# ------------------------------------------------ background scan registry ---

@dataclass
class _ScanJobState:
    scan_id: str
    channel_id: int
    source_mode: str
    label: str
    status: str = "queued"
    stage: str = "Queued"
    checked: int = 0
    total_candidates: int = 0
    matched: int = 0
    created: int = 0
    skipped: int = 0
    rejected_breakdown: dict[str, int] = field(default_factory=dict)
    message: str = ""
    error: str | None = None
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    finished_at: str | None = None
    created_ts: float = field(default_factory=lambda: datetime.now(UTC).timestamp())

    def to_out(self) -> ScanJobOut:
        return ScanJobOut(
            scan_id=self.scan_id,
            channel_id=self.channel_id,
            source_mode=self.source_mode,  # type: ignore[arg-type]
            label=self.label,
            status=self.status,  # type: ignore[arg-type]
            stage=self.stage,
            checked=self.checked,
            total_candidates=self.total_candidates,
            matched=self.matched,
            created=self.created,
            skipped=self.skipped,
            rejected_breakdown=dict(self.rejected_breakdown),
            message=self.message,
            error=self.error,
            started_at=self.started_at,
            finished_at=self.finished_at,
        )


class ScanJobRegistry:
    """Thread-safe in-memory tracker for non-blocking research scans."""

    def __init__(self, max_age_sec: int = 3600):
        self._lock = threading.Lock()
        self._jobs: dict[str, _ScanJobState] = {}
        self._max_age_sec = max_age_sec

    def _prune_locked(self) -> None:
        cutoff = datetime.now(UTC).timestamp() - self._max_age_sec
        stale = [
            sid
            for sid, job in self._jobs.items()
            if job.status in ("completed", "failed") and job.created_ts < cutoff
        ]
        for sid in stale:
            self._jobs.pop(sid, None)

    def start(self, payload: ScanRequest) -> ScanJobOut:
        label, _parsed = validate_scan_request(payload)
        scan_id = uuid.uuid4().hex[:12]
        job = _ScanJobState(
            scan_id=scan_id,
            channel_id=payload.channel_id,
            source_mode=payload.source_mode,
            label=label,
            status="queued",
            stage=f"Starting scan for {label}",
        )
        with self._lock:
            self._prune_locked()
            self._jobs[scan_id] = job

        thread = threading.Thread(
            target=self._run_worker,
            args=(scan_id, payload),
            name=f"research-scan-{scan_id}",
            daemon=True,
        )
        thread.start()
        return job.to_out()

    def get(self, scan_id: str) -> ScanJobOut | None:
        with self._lock:
            job = self._jobs.get(scan_id)
            return job.to_out() if job else None

    def _update(self, scan_id: str, **changes: Any) -> None:
        with self._lock:
            job = self._jobs.get(scan_id)
            if job is None:
                return
            for k, v in changes.items():
                setattr(job, k, v)

    def _run_worker(self, scan_id: str, payload: ScanRequest) -> None:
        self._update(scan_id, status="running", stage="Loading existing leads")
        try:
            existing_ids = load_existing_video_ids(payload.channel_id)

            def on_progress(stage: str, checked: int, total: int, matched: int) -> None:
                self._update(
                    scan_id,
                    stage=stage,
                    checked=checked,
                    total_candidates=total,
                    matched=matched,
                )

            label, ranked, rejected, checked = run_discovery_pipeline(
                payload,
                existing_video_ids=existing_ids,
                on_progress=on_progress,
            )
            created, skipped = persist_scan_results(
                payload.channel_id,
                ranked,
                update_existing=(payload.source_mode == "url"),
            )
            rej_summary = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in rejected.items())
            msg = f"Scan complete for {label}: {created} new leads saved ({checked} checked"
            if skipped:
                msg += f", {skipped} duplicates"
            if rej_summary:
                msg += f"; filtered: {rej_summary}"
            msg += ")."
            self._update(
                scan_id,
                status="completed",
                stage="Completed",
                matched=len(ranked),
                created=created,
                skipped=skipped,
                rejected_breakdown=rejected,
                message=msg,
                finished_at=datetime.now(UTC).isoformat(),
            )
        except Exception as exc:
            self._update(
                scan_id,
                status="failed",
                stage="Failed",
                error=str(exc),
                message=f"Scan failed: {exc}",
                finished_at=datetime.now(UTC).isoformat(),
            )


scan_registry = ScanJobRegistry()
