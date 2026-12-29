import tempfile
from pathlib import Path
from unittest.mock import patch
import pytest
from youtube_public_atom import parse_feed,observe_youtube_channel,canonical_channel
from local_jobs import Jobs,JobError
from public_metadata import PublicAccessBlocked
from product_trend_observations import snapshot

CID='UC'+'a'*22
CHANNEL='https://www.youtube.com/channel/'+CID
VID='aB1_cdE2fGh'
URL='https://www.youtube.com/watch?v='+VID
NOW=1767000000
def entry(cid=CID,vid=VID,link=None,views='25'):
    return f'<entry><yt:videoId>{vid}</yt:videoId><yt:channelId>{cid}</yt:channelId><title>Fixture desk lamp</title><link rel="alternate" href="{link or "https://www.youtube.com/watch?v="+vid}"/><published>2025-12-20T12:00:00Z</published><media:group><media:community><media:statistics views="{views}"/><media:starRating count="93"/></media:community></media:group></entry>'
def feed(entries):
    return ('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/"><yt:channelId>'+CID[2:]+'</yt:channelId>'+''.join(entries)+'</feed>').encode()
def test_exact_channel_id_and_own_watch_url_only():
    rows=parse_feed(feed([entry(),entry(cid='UC'+'b'*22),entry(link='https://evil.test/video/x'),entry()]),CID,NOW)
    assert len(rows)==1 and rows[0]['url']==URL and rows[0]['channelId']==CID
    assert rows[0]['observedAt']==NOW and rows[0]['publishedAt']<NOW
    assert rows[0]['views']==25 and rows[0]['likes'] is None and rows[0]['comments'] is None
    assert len(rows[0]['htmlSha256'])==64
    assert parse_feed(feed([entry(link='https://www.youtube.com/shorts/'+VID)]),CID,NOW)[0]['url']=='https://www.youtube.com/shorts/'+VID
    assert canonical_channel(CHANNEL+'/')==CHANNEL and canonical_channel('https://www.youtube.com/@fake') is None
def test_xml_and_access_fail_closed():
    assert parse_feed(b'<!DOCTYPE feed [<!ENTITY x "x">]><feed/>',CID,NOW)==[]
    assert parse_feed(feed([entry()]),'UC'+'b'*22,NOW)==[]
    calls=[]
    def blocked(cid,timeout):
        calls.append(cid);raise PublicAccessBlocked()
    assert observe_youtube_channel(CHANNEL,blocked)=={'status':'blocked'} and calls==[CID]
    assert observe_youtube_channel('https://bad.example/channel/'+CID,blocked)=={'status':'unavailable'} and calls==[CID]
def test_queue_platform_cooldown_and_private_share():
    with tempfile.TemporaryDirectory() as d:
        jobs=Jobs(Path(d)/'q.sqlite',lambda:NOW)
        t=jobs.enqueue('admin',{'url':'https://www.tiktok.com/@demo','confirmPublic':True})
        claim=jobs.claim();assert claim['id']==t['id']
        jobs.complete({**claim,'status':'blocked'})
        j=jobs.enqueue('admin',{'url':CHANNEL,'confirmPublic':True})
        claim=jobs.claim();assert claim['id']==j['id']
        evidence=parse_feed(feed([entry()]),CID,NOW)[0]
        with pytest.raises(JobError):jobs.complete({**claim,'status':'observed','observations':[{**evidence,'channelId':'UC'+'b'*22}]})
        with pytest.raises(JobError):jobs.complete({**claim,'status':'observed','observations':[{**evidence,'likes':4}]})
        jobs.complete({**claim,'status':'observed','observations':[evidence]})
        assert jobs.public_observations()==[]
        request={'id':j['id'],'videoUrl':URL,'category':'Maison & Décoration','productLabel':'Desk lamp','confirmShare':True}
        with pytest.raises(JobError):jobs.share('other-admin',request)
        jobs.share('admin',request)
        rows=jobs.public_observations();assert len(rows)==1
        assert rows[0]['id']==VID and rows[0]['sourcePlatform']=='youtube' and rows[0]['observationSource']=='youtube_public_atom'
        assert rows[0]['publishedAt']!=rows[0]['observedAt'] and rows[0]['likes'] is None
        assert 'htmlSha256' not in rows[0] and 'owner' not in rows[0]
        assert snapshot([],[],{},rows)['videos']==rows
        assert jobs.unshare('other-admin',request)['removed'] is False
        assert jobs.unshare('admin',request)['removed'] is True
        assert jobs.public_observations()==[]
