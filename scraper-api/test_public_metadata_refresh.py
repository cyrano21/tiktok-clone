import json
import sys
import urllib.error
from pathlib import Path
from unittest.mock import patch
import pytest
import public_metadata as p
import enrich_catalog as e
import api_server as api

URL="https://www.tiktok.com/@tiktok/video/1234567890123456789"
VID="1234567890123456789"
STAMP="2026-12-29T18:00:00Z"
def public_html(stats=None,author="tiktok"):
 return '<script id="SIGI_STATE">'+json.dumps({"ItemModule":{VID:{"id":VID,"desc":"Useful caption","author":author,"stats":stats or {},"video":{"duration":12}}}})+'</script>'
def test_public_metadata_exact_identity_missing_vs_zero():
 reader=p.PublicProfileReader(max_requests=1,fetch=lambda *a,**k:(public_html({"playCount":0,"diggCount":3,"commentCount":0}),STAMP))
 rows=reader.profile("tiktok",2)
 assert len(rows)==1 and rows[0]["url"]==URL
 assert rows[0]["views"]==0 and rows[0]["comments"]==0 and rows[0]["shares"] is None
 assert rows[0]["_observed_at"]==STAMP
 assert reader.profile("tiktok",3)==[]
 assert p.PublicProfileReader(max_requests=1,fetch=lambda *a,**k:(public_html(author="different"),STAMP)).profile("tiktok",1)==[]
def test_challenge_stops_all_public_requests():
 calls=[]
 def blocked(*a,**k):calls.append(a);raise p.PublicAccessBlocked("HTTP 403")
 reader=p.PublicProfileReader(fetch=blocked)
 assert reader.profile("tiktok",2)==[]
 assert reader.profile("spotify",2)==[]
 assert len(calls)==1 and reader.blocked
 assert p.exact_tiktok_url("https://www.tiktok.com.evil.example/@tiktok") is None
 assert p.exact_tiktok_url("https://www.tiktok.com/@other/video/"+VID,username="tiktok",video=True) is None
def test_default_profiles_never_apify_even_if_token(tmp_path,monkeypatch):
 monkeypatch.setattr(e,"ROOT",tmp_path);monkeypatch.setenv("SCRAPER_REFRESH_SOURCE","profiles")
 monkeypatch.setattr(sys,"argv",["enrich_catalog.py","--comments","6"])
 prior=[{"video_id":"old","cid":"old-a","text":"old"}]
 (tmp_path/"comments.json").write_text(json.dumps(prior))
 monkeypatch.setattr(e,"_load_token",lambda:"sentinel")
 monkeypatch.setattr(e,"extract_profile_videos",lambda *a:[])
 with patch.object(e,"apify_search_hashtag") as paid,patch.object(e,"fetch_video_comments") as comments:
  assert e.main()==1
  paid.assert_not_called();comments.assert_not_called()
 assert json.loads((tmp_path/"comments.json").read_text())==prior
@pytest.mark.parametrize("code",[401,403,429])
def test_apify_refusal_stops_all_calls_and_only_explicit_public_fallback(code,tmp_path,monkeypatch):
 monkeypatch.setattr(e,"ROOT",tmp_path);monkeypatch.setenv("SCRAPER_REFRESH_SOURCE","apify-fallback")
 monkeypatch.setattr(sys,"argv",["enrich_catalog.py","--comments","6"])
 monkeypatch.setattr(e,"_load_token",lambda:"sentinel")
 row=p.PublicProfileReader(max_requests=1,fetch=lambda *a,**k:(public_html({"playCount":0}),STAMP)).profile("tiktok",1)[0]
 err=urllib.error.HTTPError("https://api.apify.com/",code,"denied",{},None)
 with patch.object(e,"apify_search_hashtag",side_effect=err) as paid,patch.object(e,"extract_profile_videos",return_value=[row]) as public,patch.object(e,"fetch_video_comments") as comments:
  assert e.main()==0
  assert paid.call_count==1 and public.call_count>0
  comments.assert_not_called()
 assert len(json.loads((tmp_path/"comments.json").read_text()))==1
def test_apify_only_refusal_never_uses_public(tmp_path,monkeypatch):
 monkeypatch.setattr(e,"ROOT",tmp_path);monkeypatch.setenv("SCRAPER_REFRESH_SOURCE","apify")
 monkeypatch.setattr(sys,"argv",["enrich_catalog.py"])
 monkeypatch.setattr(e,"_load_token",lambda:"sentinel")
 err=urllib.error.HTTPError("https://api.apify.com/",401,"denied",{},None)
 with patch.object(e,"apify_search_hashtag",side_effect=err) as paid,patch.object(e,"extract_profile_videos") as public:
  assert e.main()==1;assert paid.call_count==1;public.assert_not_called()
def test_merge_keeps_old_comments_and_never_reinherits_metrics(tmp_path):
 from datetime import datetime,timezone
 stamp=datetime.now(timezone.utc).isoformat()
 old=[{"video_id":VID,"cid":"comment-1","text":"actual comment","video_views":300,"video_likes":20,"video_shares":40,"create_time":"2025-01-01"},
      {"video_id":"old-video","cid":"old-1","video_title":"historical"}]
 fresh={"video_id":VID,"cid":"feed-"+VID,"video_title":"Fresh observation","video_views":0,"video_likes":None,"video_comment_count":0,"_observed_at":stamp,"_observation_source":"tiktok_public_html"}
 path=tmp_path/"comments.json";path.write_text(json.dumps(old))
 assert e.persist_observations(path,[fresh]);records=json.loads(path.read_text())
 assert len(records)==3
 video=next(v for v in api._unique_videos(records) if v["id"]==VID)
 assert video["views"]==0 and video["commentCount"]==0 and video["metricAvailability"]["comments"]
 assert "likes" not in video and "shares" not in video
 assert video["collectedCommentCount"]==1 and len(video["comments"])==1
 stats=api._summary(records);assert stats["totalComments"]==2 and stats["lastScraped"]==api._observed_at(fresh)
 assert api._summary(old)["lastScraped"]==""
def test_invalid_legacy_archive_not_overwritten(tmp_path):
 path=tmp_path/"comments.json";path.write_text("invalid json")
 assert not e.persist_observations(path,[{"video_id":VID,"cid":"feed-"+VID}])
 assert path.read_text()=="invalid json"
