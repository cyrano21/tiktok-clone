"""Public YouTube channel Atom metadata. No API key, audio, video, cookies or
HTML scraping. Read one fixed feed; the worker's existing lease/time budget
covers DNS and read delays. Ownership of a video is not a usage licence."""
from datetime import datetime, timezone
import hashlib
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from public_metadata import NoRedirect, PublicAccessBlocked, numeric

CHANNEL=re.compile(r"UC[A-Za-z0-9_-]{22}")
VIDEO=re.compile(r"[A-Za-z0-9_-]{11}")
NS={"a":"http://www.w3.org/2005/Atom","yt":"http://www.youtube.com/xml/schemas/2015","media":"http://search.yahoo.com/mrss/"}
MAX_BYTES=262144


def youtube_channel(value):
    if not isinstance(value,str):return None
    match=re.fullmatch(r"https://www\.youtube\.com/channel/(UC[A-Za-z0-9_-]{22})/?",value)
    return match.group(1) if match else None


def youtube_video(value):
    if not isinstance(value,str):return None
    match=re.fullmatch(r"https://www\.youtube\.com/(?:watch\?v=|shorts/)([A-Za-z0-9_-]{11})",value)
    return match.group(1) if match else None


def canonical_channel(value):
    cid=youtube_channel(value)
    return f"https://www.youtube.com/channel/{cid}" if cid else None


def canonical_video(value):
    vid=youtube_video(value)
    return value if vid else None


def date_epoch(value):
    if not isinstance(value,str) or len(value)>64:return None
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        if dt.tzinfo is None:return None
        return int(dt.timestamp())
    except (ValueError,TypeError,OverflowError,OSError):return None


def parse_feed(raw,channel_id,now=None):
    if not CHANNEL.fullmatch(channel_id or "") or len(raw)>MAX_BYTES:return []
    text=raw.decode("utf-8","strict")
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():return []
    doc=ET.fromstring(text)
    if doc.tag!="{http://www.w3.org/2005/Atom}feed":return []
    now=int(time.time()) if now is None else now
    feed_id=doc.findtext("yt:channelId",namespaces=NS)
    # The published Atom feed-level ID may omit the UC prefix; each entry
    # MUST still attest the exact full channel ID.
    if feed_id not in (channel_id,channel_id[2:]):return []
    fingerprint=hashlib.sha256(raw).hexdigest()
    result=[];seen=set()
    for entry in doc.findall("a:entry",NS)[:30]:
        vid=entry.findtext("yt:videoId",namespaces=NS)
        owner=entry.findtext("yt:channelId",namespaces=NS)
        if not vid or not VIDEO.fullmatch(vid) or owner!=channel_id or vid in seen:continue
        links=[link.get("href") for link in entry.findall("a:link",NS) if link.get("rel")=="alternate"]
        if len(links)!=1 or not isinstance(links[0],str):continue
        url=links[0].replace("http://www.youtube.com/","https://www.youtube.com/",1) if links[0].startswith("http://www.youtube.com/") else links[0]
        if youtube_video(url)!=vid:continue
        title=(entry.findtext("a:title",namespaces=NS) or "").strip()
        published=date_epoch(entry.findtext("a:published",namespaces=NS))
        if not title or published is None or published>now or published<0:continue
        stats=entry.find("media:group/media:community/media:statistics",NS)
        # Rating count is not a like count. Only the explicit views attribute
        # is used; absent likes/comments/shares stay null.
        views=numeric(stats.get("views")) if stats is not None else None
        result.append({"url":url,"channelId":owner,"title":title[:500],"publishedAt":published,
                       "observedAt":now,"htmlSha256":fingerprint,"views":views,
                       "likes":None,"comments":None,"shares":None,"saves":None,"duration":None})
        seen.add(vid)
        if len(result)>=5:break
    return result


def read_channel_feed(channel_id,timeout=8):
    if not CHANNEL.fullmatch(channel_id or ""):raise ValueError("Invalid channel")
    # Atom resource advertised by the YouTube channel pages. No user-provided
    # host, query, credentials, redirect or arbitrary outbound URL.
    url=f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    request=urllib.request.Request(url,headers={"User-Agent":"OrkyPublicMetadata/1.0","Accept":"application/atom+xml,text/xml","Accept-Encoding":"identity"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=timeout) as response:
            if response.status!=200 or response.headers.get("Content-Type","").split(";")[0].strip().lower() not in ("application/atom+xml","application/xml","text/xml"):
                raise PublicAccessBlocked("Public feed unavailable or access restricted")
            raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise ValueError("Feed too large")
            return raw
    except urllib.error.HTTPError as error:
        if error.code in (401,403,429):raise PublicAccessBlocked(f"Public feed HTTP {error.code}") from None
        raise


def observe_youtube_channel(url,fetch=read_channel_feed):
    cid=youtube_channel(url)
    if not cid or canonical_channel(url)!=url:return {"status":"unavailable"}
    try:
        observations=parse_feed(fetch(cid,timeout=8),cid)
        return {"status":"observed","observations":observations} if observations else {"status":"unavailable"}
    except PublicAccessBlocked:return {"status":"blocked"}
    except (ValueError,UnicodeError,ET.ParseError,OSError):return {"status":"unavailable"}
