"""Enrichit le catalogue vidéo ORKY avec de vraies références TikTok.

Priorités de collecte :
1. Apify pour les tendances par hashtag quand un token est configuré.
2. yt-dlp pour les profils officiels.
3. Scrapling pour redécouvrir les URLs publiques d'un profil ou récupérer les
   métadonnées OpenGraph lorsqu'un changement de DOM casse l'énumération yt-dlp.

Scrapling reste un fallback de recherche publique : il ne remplace ni l'API
TikTok, ni yt-dlp pour le média, ni les règles ORKY qui séparent strictement les
références externes des vidéos natives.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from tempfile import NamedTemporaryFile
from public_metadata import PublicProfileReader, exact_tiktok_url, numeric, observed_now
from pathlib import Path

ROOT = Path(__file__).parent
APIFY_TOKEN = os.environ.get("APIFY_TOKEN") or ""
APIFY_ACTOR = "clockworks~tiktok-scraper"
APIFY_API = "https://api.apify.com/v2"

CATEGORIES = {
    "Trending": {
        "hashtags": ["foryou", "viral", "trending"],
        "profiles": ["tiktok", "buzzfeed", "nowthis", "goodnews"],
    },
    "Music": {
        "hashtags": ["music", "newsong", "viralmusic"],
        "profiles": ["spotify", "universalmusicgroup", "warnermusic", "columbiarecords"],
    },
    "Comedy": {
        "hashtags": ["comedy", "funny", "skit", "prank"],
        "profiles": ["netflix", "primevideo", "hbo", "comedycentral"],
    },
    "Sports": {
        "hashtags": ["sports", "football", "basketball", "workout"],
        "profiles": ["espn", "nba", "nfl", "fifaworldcup", "nike"],
    },
    "Food": {
        "hashtags": ["recipe", "cooking", "food", "baking"],
        "profiles": ["tasty", "foodnetwork", "thedailymeal", "buzzfeedtasty"],
    },
    "Beauty": {
        "hashtags": ["beauty", "makeup", "skincare", "hairtok"],
        "profiles": ["sephora", "maybelline", "nyxcosmetics", "lorealparis"],
    },
}

CATEGORY_KEYWORDS = {
    "Trending": ["fyp", "foryou", "trending", "viral", "foryoupage"],
    "Music": ["music", "song", "sound", "remix", "cover"],
    "Comedy": ["comedy", "funny", "humor", "humour", "prank", "joke", "skit"],
    "Sports": ["sport", "football", "soccer", "basketball", "nba", "nfl", "fitness", "workout"],
    "Food": ["food", "recipe", "cooking", "cook", "tasty", "baking", "bake", "eat"],
    "Beauty": ["beauty", "makeup", "skincare", "hair", "glam", "cosmetics"],
}


def _load_token() -> str:
    token = APIFY_TOKEN
    if token:
        return token
    env_path = ROOT / ".env"
    if not env_path.exists():
        return ""
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("APIFY_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _apify_request(path: str, method: str = "GET", payload=None):
    token = _load_token()
    sep = "&" if "?" in path else "?"
    url = f"{APIFY_API}{path}{sep}token={token}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def apify_search_hashtag(tag: str, count: int) -> list[dict]:
    start = _apify_request(
        f"/acts/{APIFY_ACTOR}/runs",
        method="POST",
        payload={"hashtags": [tag], "resultsPerPage": count, "shouldDownloadVideos": False, "shouldDownloadCovers": False, "shouldDownloadSubtitles": False, "shouldDownloadSlideshowImages": False},
    )
    run_id = start.get("data", {}).get("id")
    if not run_id:
        return []

    status = "RUNNING"
    for _ in range(40):
        time.sleep(10)
        status = _apify_request(f"/actor-runs/{run_id}").get("data", {}).get("status", "RUNNING")
        if status in ("SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"):
            break
    if status != "SUCCEEDED":
        return []

    items = _apify_request(f"/actor-runs/{run_id}/dataset/items?clean=true")
    output: list[dict] = []
    observed=observed_now()
    for item in items if isinstance(items, list) else []:
        vid = str(item.get("id") or "").strip()
        if not vid:
            continue
        author = item.get("authorMeta") or {}
        video = item.get("videoMeta") or {}
        music = item.get("musicMeta") or {}
        output.append({
            "id": vid,
            "title": str(item.get("text") or ""),
            "thumbnail": str(video.get("coverUrl") or video.get("originalCoverUrl") or ""),
            "views": numeric(item.get("playCount")),
            "likes": numeric(item.get("diggCount")),
            "shares": numeric(item.get("shareCount")),
            "saves": numeric(item.get("collectCount")),
            "duration": numeric(video.get("duration")),
            "comments": numeric(item.get("commentCount")),
            "_observed_at": observed, "_observation_source": "apify_tiktok_hashtag",
            "author": str(author.get("name") or ""),
            "author_name": str(author.get("nickName") or author.get("name") or ""),
            "create_time": str(item.get("createTimeISO") or ""),
            "url": str(item.get("webVideoUrl") or ""),
            "hashtags": [h.get("name") for h in (item.get("hashtags") or []) if h.get("name")],
            "music": {
                "id": str(music.get("musicId") or ""),
                "title": str(music.get("musicName") or ""),
                "artist": str(music.get("musicAuthor") or ""),
                "cover": str(music.get("coverMedium") or music.get("coverLarge") or music.get("coverThumb") or ""),
            },
        })
    return output


def fetch_video_comments(video: dict, count: int) -> list[dict]:
    sys.path.insert(0, str(ROOT))
    from apify_source import ACTOR_COMMENTS, get_token, normalize_comments, run_actor

    if not get_token():
        return []
    url = video.get("url") or f"https://www.tiktok.com/video/{video['id']}"
    try:
        items = run_actor(
            ACTOR_COMMENTS,
            url,
            count,
            get_token(),
            logger=lambda *a, **k: None,
            poll_interval=5,
            timeout_seconds=150,
        )
        comments = normalize_comments(items, url)
    except Exception as error:
        if apify_access_code(error):
            raise
        return []

    rows = []
    for i, comment in enumerate(comments[:count]):
        rows.append({
            "cid": str(comment.get("cid") or comment.get("id") or f"c-{video['id']}-{i}"),
            "text": comment.get("text") or "",
            "username": comment.get("username") or "",
            "nickname": comment.get("nickname") or comment.get("username") or "",
            "likes": comment.get("likes") or 0,
            "reply_count": comment.get("reply_count") or 0,
            "create_time": comment.get("create_time") or 0,
            "replies": comment.get("replies") or [],
            "video_id": video["id"],
            "video_title": video.get("title") or "",
            "video_views": video.get("views"),
            "video_likes": video.get("likes"),
            "video_shares": video.get("shares"),
            "video_saves": video.get("saves"),
            "video_duration": video.get("duration"),
            "video_comment_count": video.get("comments"),
            "_observed_at": video.get("_observed_at"), "_observation_source": video.get("_observation_source"),
            "video_thumbnail": video.get("thumbnail") or "",
            "video_music_id": (video.get("music") or {}).get("id") or "",
            "video_music_title": (video.get("music") or {}).get("title") or "",
            "video_music_artist": (video.get("music") or {}).get("artist") or "",
            "video_music_cover": (video.get("music") or {}).get("cover") or "",
            "video_url": url,
            "video_author_username": video.get("author") or "",
            "video_author_nickname": video.get("author_name") or video.get("author") or "",
            "author_username": video.get("author") or "",
            "author_nickname": video.get("author_name") or video.get("author") or "",
            "video_created_at": video.get("create_time") or "",
            "_category": video.get("_category") or "",
            "_category_keywords": video.get("_keywords") or [],
            "hashtags": video.get("hashtags") or [],
        })
    return rows


def apify_access_code(error):
    # apify_source wraps HTTPError in RuntimeError. Follow only the exception
    # chain, not text containing credentials or provider response bodies.
    current=error
    for _ in range(8):
        if isinstance(current, urllib.error.HTTPError) and current.code in (401,403,429):
            return current.code
        current=getattr(current,"__cause__",None)
        if current is None:break
    return None


def refresh_source():
    if "--profiles" in sys.argv:return "profiles"
    if "--apify" in sys.argv:return "apify"
    mode=os.environ.get("SCRAPER_REFRESH_SOURCE","profiles").strip().lower()
    if mode not in ("profiles","apify","apify-fallback"):raise ValueError("Invalid SCRAPER_REFRESH_SOURCE")
    return mode


def extract_profile_videos(username, limit, reader=None):
    return (reader or PublicProfileReader()).profile(username,limit)


def valid_video(video):
    if not isinstance(video,dict):return False
    url=exact_tiktok_url(video.get("url",""),video=True)
    return bool(url and url.rsplit("/",1)[1]==str(video.get("id","")) and isinstance(video.get("title"),str) and video["title"].strip()
                and video.get("_observed_at") and video.get("_observation_source") in ("tiktok_public_html","apify_tiktok_hashtag"))


def merge_observations(old, new):
    # Keep historical observations/comments and replace only exact video feed
    # rows that have genuinely new metadata. Do not copy old unknown metrics
    # into the fresh observation. Deduplication is by source video + row ID.
    indexed={}; unkeyed=[]
    for row in [*old,*new]:
        if not isinstance(row,dict):continue
        vid=str(row.get("video_id") or "")
        cid=str(row.get("cid") or row.get("id") or "")
        if not vid or not cid:
            unkeyed.append(row);continue
        indexed[(vid,cid)]=row
    return [*unkeyed,*indexed.values()]


def persist_observations(path, rows):
    if not rows:return False
    prior=[]
    prior_path=path if path.exists() else ROOT / "comments.json"
    if prior_path.exists():
        try:
            prior=json.loads(prior_path.read_text(encoding="utf-8"))
            if not isinstance(prior,list):raise ValueError("Existing catalogue is not a list")
        except (ValueError,OSError):
            print("[ERROR] Existing catalogue unreadable; preserved")
            return False
    merged=merge_observations(prior,rows)
    if not merged:return False
    path.parent.mkdir(parents=True,exist_ok=True)
    temp_name=None
    try:
        with NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as handle:
            temp_name=handle.name
            json.dump(merged,handle,ensure_ascii=False,indent=1)
            handle.flush();os.fsync(handle.fileno())
        os.replace(temp_name,path)
        return True
    finally:
        if temp_name and os.path.exists(temp_name):os.unlink(temp_name)


def _arg_int(name: str, default: int) -> int:
    if name in sys.argv:
        try:
            return int(sys.argv[sys.argv.index(name) + 1])
        except (ValueError, IndexError):
            pass
    return default


def main() -> int:
    per = max(1,min(10,_arg_int("--per", 10)))
    comments_per_video = max(0,min(6,_arg_int("--comments", 0)))
    workers = 1  # stop paid actor calls immediately on access/quota refusal
    out_path = ROOT / "comments.json"
    if "--out" in sys.argv:
        out_path = ROOT / sys.argv[sys.argv.index("--out") + 1]

    mode=refresh_source()
    use_apify=mode in ("apify","apify-fallback")
    apify_allowed=use_apify and bool(_load_token())
    if use_apify and not apify_allowed:
        print("[APIFY] Token not configured")
        if mode=="apify":return 1
    print(f"[SOURCE] {mode}; public metadata only unless Apify explicitly selected")
    reader=PublicProfileReader(max_requests=24,max_seconds=120)
    all_videos=[]; global_ids=set(); apify_runs=0; apify_budget=max(1,min(6,_arg_int("--apify-max-runs",6)))
    for category,cfg in CATEGORIES.items():
        keywords=CATEGORY_KEYWORDS[category];category_videos=[]
        print(f"== {category}")
        def add(videos):
            for video in videos:
                if len(category_videos)>=per:break
                if not valid_video(video) or video["id"] in global_ids:continue
                global_ids.add(video["id"]);video["_category"]=category;video["_keywords"]=keywords
                category_videos.append(video)
        if apify_allowed:
            for tag in cfg["hashtags"]:
                if len(category_videos)>=per or apify_runs>=apify_budget:break
                apify_runs+=1
                try:add(apify_search_hashtag(tag,per))
                except Exception as error:
                    code=apify_access_code(error)
                    if code:
                        print(f"[APIFY] HTTP {code}; all subsequent Apify calls stopped")
                        apify_allowed=False;break
                    print(f"[APIFY] {type(error).__name__}; hashtag unavailable")
        if mode=="profiles" or (mode=="apify-fallback" and (not apify_allowed or apify_runs>=apify_budget)):
            for username in cfg["profiles"]:
                if len(category_videos)>=per or reader.blocked or reader.remaining<=0:break
                add(extract_profile_videos(username,per,reader))
        all_videos.extend(category_videos)
        print(f"  => {len(category_videos)} videos kept for {category}")

    if not all_videos:
        print("[ERROR] No videos fetched at all")
        return 1

    rows: list[dict] = []
    for video in all_videos:
        title = video.get("title") or ""
        vid = video["id"]
        keywords = video.get("_keywords") or []
        hashtags = video.get("hashtags") or []
        merged = list(dict.fromkeys([str(h).lower() for h in hashtags]))
        video["hashtags"] = merged
        rows.append({
            "cid": f"feed-{vid}",
            "text": title or f"Video by @{video.get('author') or 'tiktok'}",
            "username": video.get("author") or "tiktok",
            "nickname": video.get("author_name") or video.get("author") or "tiktok",
            "likes": video.get("likes"),
            "reply_count": None,
            "create_time": video.get("create_time") or "",
            "video_id": vid,
            "video_title": title,
            "video_views": video.get("views"),
            "video_likes": video.get("likes"),
            "video_shares": video.get("shares"),
            "video_saves": video.get("saves"),
            "video_duration": video.get("duration"),
            "video_comment_count": video.get("comments"),
            "_observed_at": video.get("_observed_at"), "_observation_source": video.get("_observation_source"),
            "video_thumbnail": video.get("thumbnail") or "",
            "video_music_id": (video.get("music") or {}).get("id") or "",
            "video_music_title": (video.get("music") or {}).get("title") or "",
            "video_music_artist": (video.get("music") or {}).get("artist") or "",
            "video_music_cover": (video.get("music") or {}).get("cover") or "",
            "video_url": video.get("url") or "",
            "video_author_username": video.get("author") or "",
            "video_author_nickname": video.get("author_name") or "",
            "author_username": video.get("author") or "",
            "author_nickname": video.get("author_name") or "",
            "video_created_at": video.get("create_time") or "",
            "_category": video.get("_category") or "",
            "_category_keywords": keywords,
            "hashtags": merged,
        })

    if comments_per_video>0 and apify_allowed:
        for video in all_videos:
            if apify_runs>=apify_budget:break
            if video.get("_observation_source")!="apify_tiktok_hashtag":continue
            apify_runs+=1
            try:rows.extend(fetch_video_comments(video,comments_per_video))
            except Exception as error:
                code=apify_access_code(error)
                if code:
                    print(f"[APIFY] HTTP {code}; remaining comment runs stopped")
                    break
    elif comments_per_video>0:
        print("[SOURCE] Comment collection skipped (no permitted Apify run)")
    if not persist_observations(out_path,rows):return 1
    print(f"[OK] {len(rows)} fresh observation rows merged into catalogue")
    return 0


if __name__ == "__main__":
    sys.exit(main())
