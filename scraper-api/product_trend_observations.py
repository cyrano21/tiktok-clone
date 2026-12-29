"""Small public trend metadata contract; never returns comments, media or private jobs."""
from public_metadata import exact_tiktok_url, numeric
from datetime import datetime, timezone

CATEGORIES=("Mode & Accessoires","Bijoux & Montres","Beauté & Soins","Maison & Décoration",
            "Cuisine & Art de la table","Sport & Fitness","High-Tech & Gadgets","Bébé & Enfants",
            "Animaux","Auto & Moto","Jardin & Extérieur","Bureau & Productivité","Jeux & Loisirs créatifs")
SOURCE_TYPES=("tiktok_public_html","apify_tiktok_hashtag","local_agent_public_html")


def exact_source(row):
    vid=str(row.get("video_id") or "")
    for key in ("url","video_url","source_url"):
        v=exact_tiktok_url(row.get(key),video=True)
        if v and v.rsplit("/",1)[1]==vid:return v
    return None


def _safe_stamp(value):
    if not isinstance(value,str):return None
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        if dt.tzinfo is None or dt>datetime.now(timezone.utc):return None
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
    except (ValueError,TypeError):return None


def snapshot(videos, original_rows, stats, shared=()):
    # Provenance independent of the legacy feed URL fallback.
    sources={}; stamps=set()
    for row in original_rows:
        url=exact_source(row)
        if url:
            sources.setdefault(str(row.get("video_id")),set()).add(url)
            stamp=_safe_stamp(row.get("_observed_at"))
            if stamp and row.get("_observation_source") in SOURCE_TYPES:stamps.add((url,stamp,row.get("_observation_source")))
    found={}
    for row in videos:
        vid=str(row.get("id") or "")
        url=exact_tiktok_url(row.get("url"),video=True)
        # Exclude guessed source, contradictory identity, and media-only rows.
        if not url or sources.get(vid)!={url} or not isinstance(row.get("title"),str) or not row["title"].strip():continue
        obs=_safe_stamp(row.get("observedAt")) if row.get("observationSource") in SOURCE_TYPES else None
        if obs and (url,obs,row.get("observationSource")) not in stamps:obs=None
        available=row.get("metricAvailability") or {}
        title=row["title"][:500]
        tags=[x[:100] for x in row.get("hashtags",[]) if isinstance(x,str)][:20]
        found[vid]={"id":vid,"url":url,"title":title,"observedAt":obs,
                    "sourceIdentityVerified":True,"observationSource":row.get("observationSource") if obs else None,
                    "hashtags":tags,"category":row.get("category") if row.get("category") in CATEGORIES else None,
                    "views":numeric(row.get("views")) if available.get("views") is True else None,
                    "likes":numeric(row.get("likes")) if available.get("likes") is True else None,
                    "commentCount":numeric(row.get("commentCount")) if available.get("comments") is True else None,
                    "shares":numeric(row.get("shares")) if available.get("shares") is True else None,
                    "metricAvailability":{k:available.get(k) is True for k in ("views","likes","comments","shares")}}
    # Explicit admin sharing is metadata-only. Private observations never enter
    # this DTO by default. Latest valid observation wins, conflicting URL drops.
    conflicts=set()
    for row in shared:
        if not row.get("productLabel"):continue
        vid=("youtube:"+row["id"]) if row.get("sourcePlatform")=="youtube" else row["id"]
        if vid in conflicts:continue
        prior=found.get(vid)
        if prior and (prior["url"]!=row["url"] or (prior.get("productLabel") and (prior["productLabel"],prior.get("category"))!=(row["productLabel"],row.get("category")))):
            found.pop(vid,None);conflicts.add(vid);continue
        if not prior or (row.get("observedAt") or "")>=(prior.get("observedAt") or ""):found[vid]=row
    ordered=sorted(found.values(),key=lambda r:(bool(r.get("category")),r.get("observedAt") or "",r.get("id")),reverse=True)[:200]
    return {"contract":"orky-public-trend-observations-v1","stats":{"lastScraped":_safe_stamp(stats.get("lastScraped")),"totalVideos":len(found)},"videos":ordered}
