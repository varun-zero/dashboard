import json
import subprocess
import time
from pathlib import Path
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from app.services.youtube_auth import get_youtube_client

RETRIABLE_STATUS_CODES = {500, 502, 503, 504}

def probe_video(file_path: str) -> dict:
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate:format=duration",
        "-of", "json", file_path,
    ]
    out = subprocess.check_output(cmd, text=True)
    data = json.loads(out)
    stream = data["streams"][0]
    width = int(stream["width"])
    height = int(stream["height"])
    duration = float(data["format"]["duration"])
    return {
        "width": width,
        "height": height,
        "duration_sec": round(duration, 2),
        "is_short_eligible": (height >= width) and (duration <= 180.0),
    }

def upload_short(
    slug: str,
    file_path: str,
    title: str,
    description: str,
    tags: list[str],
    category_id: str = "22",
    privacy_status: str = "public",
    publish_at_iso: str | None = None,
    thumbnail_path: str | None = None,
) -> dict:
    meta = probe_video(file_path)
    if not meta["is_short_eligible"]:
        raise ValueError(
            f"Video fails Shorts criteria (vertical/square & <=180s): {meta}"
        )

    if "#shorts" not in title.lower() and "#shorts" not in description.lower():
        description = f"{description.strip()}\n\n#Shorts".strip()

    status_body = {
        "privacyStatus": "private" if publish_at_iso else privacy_status,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at_iso:
        status_body["publishAt"] = publish_at_iso

    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": tags,
            "categoryId": category_id,
        },
        "status": status_body,
    }

    youtube = get_youtube_client(slug)
    media = MediaFileUpload(file_path, mimetype="video/mp4", chunksize=4 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    retries = 0
    while response is None:
        try:
            _status, response = request.next_chunk()
        except HttpError as e:
            # Never retry 403 quotaExceeded — stop immediately to avoid wasting quota
            if e.resp.status == 403 and "quotaExceeded" in str(e):
                raise RuntimeError("YouTube API daily upload quota exceeded (HTTP 403).") from e
            if e.resp.status in RETRIABLE_STATUS_CODES and retries < 5:
                retries += 1
                time.sleep(2 ** retries)
                continue
            raise

    video_id = response["id"]
    thumb_applied = False
    if thumbnail_path and Path(thumbnail_path).exists():
        # Shorts custom thumbnails apply cleanly once upload processing completes
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumbnail_path),
            ).execute()
            thumb_applied = True
        except HttpError:
            thumb_applied = False

    return {"youtube_video_id": video_id, "thumbnail_applied": thumb_applied, "probe": meta}
