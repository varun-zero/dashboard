import yt_dlp

def scan_youtube_shorts_outliers(
    query: str,
    max_results: int = 15,
    min_ratio: float = 2.0,
) -> list[dict]:
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": False,
        "ignoreerrors": True,
    }
    leads = []
    search_target = f"ytsearch{max_results}:{query} #shorts"
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(search_target, download=False)
        for entry in (info or {}).get("entries", []):
            if not entry:
                continue
            duration = int(entry.get("duration") or 0)
            views = int(entry.get("view_count") or 0)
            subs = int(entry.get("channel_follower_count") or 0)
            if duration == 0 or duration > 180:
                continue
            ratio = round(views / max(subs, 100), 2)
            if ratio >= min_ratio:
                leads.append({
                    "platform": "youtube_shorts",
                    "source_url": entry.get("webpage_url"),
                    "source_title": entry.get("title", "")[:300],
                    "creator_name": entry.get("uploader", "")[:120],
                    "creator_subscribers": subs,
                    "views": views,
                    "outlier_ratio": ratio,
                    "duration_sec": duration,
                })
    leads.sort(key=lambda x: x["outlier_ratio"], reverse=True)
    return leads
