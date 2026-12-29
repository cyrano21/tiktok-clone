"""Bounded public HTML metadata. No login, proxy, stealth headers, media
downloads, CAPTCHA interaction, or retry on blocked access."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from datetime import datetime, timezone


class PublicAccessBlocked(RuntimeError):
    pass


def observed_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def numeric(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value >= 0:
        return value
    if isinstance(value, str) and value.isdigit() and len(value) <= 16:
        return int(value)
    return None


PROFILE = re.compile(r"^/[\@]([A-Za-z0-9._]{1,64})$")
VIDEO = re.compile(r"^/[\@]([A-Za-z0-9._]{1,64})/video/(\d{10,25})/?$")


def exact_tiktok_url(value, *, username=None, video=False):
    try:
        p = urlsplit(value)
        if p.scheme != "https" or p.netloc != "www.tiktok.com" or p.username or p.password:
            return None
        match = (VIDEO if video else PROFILE).fullmatch(p.path)
        if not match or username and match.group(1).lower() != username.lower():
            return None
        return "https://www.tiktok.com" + p.path.rstrip("/")
    except (ValueError, TypeError):
        return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise PublicAccessBlocked("Public page redirected; no login/challenge followed")


def read_public_html(url, timeout=10):
    if not (exact_tiktok_url(url) or exact_tiktok_url(url, video=True)):
        raise ValueError("Invalid public TikTok profile/video URL")
    request = urllib.request.Request(url, headers={"User-Agent": "OrkyPublicMetadata/1.0", "Accept": "text/html"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            if response.status != 200 or not response.headers.get("Content-Type", "").lower().startswith("text/html"):
                raise PublicAccessBlocked("Public metadata unavailable")
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError("Public metadata response too large")
            html = raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        if error.code in (401, 403, 429):
            raise PublicAccessBlocked(f"Public metadata HTTP {error.code}") from None
        raise
    if re.search(r"<title[^>]*>\s*(?:verify|captcha|human verification|access denied|log in)", html, re.I) or re.search(r'<(?:div|form)[^>]+(?:id|class)=["\'][^"\']*(?:captcha-verify|verify-bar|captcha-container)',html,re.I):
        raise PublicAccessBlocked("Public access challenge; stopped")
    return html, observed_now()


class MetadataHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]; self.meta={}; self.scripts={}; self._script=None
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=="a" and a.get("href"): self.links.append(a["href"])
        if tag=="meta" and (a.get("property") or a.get("name")) and a.get("content"):
            self.meta[a.get("property") or a.get("name")]=a["content"]
        if tag=="script" and a.get("id") in ("SIGI_STATE","__UNIVERSAL_DATA_FOR_REHYDRATION__"):
            self._script=a["id"];self.scripts[self._script]=""
    def handle_endtag(self, tag):
        if tag=="script": self._script=None
    def handle_data(self,data):
        if self._script:self.scripts[self._script]+=data


def _script_items(page):
    # Only inspect exact TikTok item structures; never infer counts from text.
    for raw in page.scripts.values():
        try: obj=json.loads(raw)
        except (ValueError,TypeError):continue
        if not isinstance(obj,dict):continue
        module=obj.get("ItemModule")
        if isinstance(module,dict):
            yield from (v for v in module.values() if isinstance(v,dict))
        scope=obj.get("__DEFAULT_SCOPE__")
        if isinstance(scope,dict):
            detail=scope.get("webapp.video-detail")
            item=((detail or {}).get("itemInfo") or {}).get("itemStruct") if isinstance(detail,dict) else None
            if isinstance(item,dict):yield item
            listing=scope.get("webapp.user-post")
            if isinstance(listing,dict):
                for candidate in listing.get("itemList") or []:
                    if isinstance(candidate,dict):yield candidate


def _safe_caption(value):
    if not isinstance(value,str):return ""
    text=value.strip()[:2000]
    return "" if text.lower() in ("tiktok","log in","verify to continue","video") else text


def _item_row(item,username,observed):
    vid=str(item.get("id") or "")
    author=item.get("author")
    if isinstance(author,dict): actual=author.get("uniqueId")
    else: actual=author
    if not re.fullmatch(r"\d{10,25}",vid) or not isinstance(actual,str) or actual.lower()!=username.lower():return None
    caption=_safe_caption(item.get("desc"))
    if not caption:return None
    stats=item.get("stats") or {}; video=item.get("video") or {}
    if not isinstance(stats,dict):stats={}
    if not isinstance(video,dict):video={}
    return {"id":vid,"title":caption,"url":f"https://www.tiktok.com/@{username}/video/{vid}","author":username,"author_name":username,
            "thumbnail":video.get("cover") if isinstance(video.get("cover"),str) else "",
            "views":numeric(stats.get("playCount")),"likes":numeric(stats.get("diggCount")),"comments":numeric(stats.get("commentCount")),
            "shares":numeric(stats.get("shareCount")),"saves":numeric(stats.get("collectCount")),
            "duration":numeric(video.get("duration")),"create_time":str(item.get("createTime") or ""),"hashtags":[],"music":{},
            "_observed_at":observed,"_observation_source":"tiktok_public_html"}


class PublicProfileReader:
    def __init__(self, *, max_requests=24, max_seconds=120, fetch=read_public_html):
        self.remaining=max(1,min(30,max_requests));self.until=time.monotonic()+max(1,min(180,max_seconds));self.fetch=fetch;self.blocked=None

    def _read(self,url):
        if self.blocked or self.remaining<1 or time.monotonic()>=self.until:return None
        self.remaining-=1
        try:return self.fetch(url,timeout=min(10,max(1,self.until-time.monotonic())))
        except PublicAccessBlocked as exc:
            self.blocked=str(exc); print(f"[PUBLIC] {self.blocked}");return None
        except (urllib.error.URLError,TimeoutError,ValueError,OSError) as exc:
            print(f"[PUBLIC] metadata unavailable ({type(exc).__name__})");return None

    def profile(self,username,limit):
        if not re.fullmatch(r"[A-Za-z0-9._]{1,64}",username):return []
        profile=f"https://www.tiktok.com/@{username}"
        result=self._read(profile)
        if not result:return []
        html,observed=result;page=MetadataHTML();page.feed(html)
        output={}
        for item in _script_items(page):
            row=_item_row(item,username,observed)
            if row:output[row["id"]]=row
        for href in page.links:
            if len(output)>=limit or self.blocked:break
            url=exact_tiktok_url(urljoin(profile,href),username=username,video=True)
            if not url:continue
            vid=url.rsplit("/",1)[1]
            if vid in output:continue
            detail=self._read(url)
            if not detail:continue
            body,stamp=detail;doc=MetadataHTML();doc.feed(body)
            for item in _script_items(doc):
                row=_item_row(item,username,stamp)
                if row and row["id"]==vid:output[vid]=row;break
            if vid in output:continue
            canonical=exact_tiktok_url(doc.meta.get("og:url",""),username=username,video=True)
            title=_safe_caption(doc.meta.get("og:description"))
            if canonical==url and title:
                output[vid]={"id":vid,"url":url,"title":title,"author":username,"author_name":username,
                    "thumbnail":doc.meta.get("og:image",""),"views":None,"likes":None,"comments":None,"shares":None,"saves":None,"duration":None,
                    "create_time":"","hashtags":[],"music":{},"_observed_at":stamp,"_observation_source":"tiktok_public_html"}
        return list(output.values())[:limit]
