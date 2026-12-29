import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import pytest
from local_jobs import Jobs,JobError
from local_agent_worker import observe_profile,bounded_observation
from public_metadata import PublicAccessBlocked
from product_trend_observations import snapshot
PROFILE='https://www.tiktok.com/@demo'
URL=PROFILE+'/video/123456789012345'
VID=URL.rsplit('/',1)[1]
def item(author='demo',vid=VID,private=False):
    return {'id':vid,'author':author,'desc':'Cooling fitness towel','privateItem':private,'stats':{'playCount':17}}
def page(items,links=()):
    return '<script id="SIGI_STATE">'+json.dumps({'ItemModule':{str(i):row for i,row in enumerate(items)}})+'</script>'+''.join(f'<a href="{href}">video</a>' for href in links)
def test_profile_scope_privacy_and_bounds():
    calls=[]
    def fetch(url,**kwargs):
        calls.append(url)
        return page([item(),item('other','123456789012346'),item('demo','123456789012347',True)],['https://evil.test/video/x','https://www.tiktok.com/@other/video/123456789012348']), ''
    r=observe_profile(PROFILE,fetch)
    assert r['status']=='observed' and len(r['observations'])==1 and r['observations'][0]['url']==URL
    assert r['observations'][0]['likes'] is None and r['observations'][0]['views']==17
    assert calls==[PROFILE]
def test_profile_challenge_aborts_any_partial_result():
    calls=[]
    def fetch(url,**kwargs):
        calls.append(url)
        if url==PROFILE:return page([item()], [PROFILE+'/video/123456789012346']), ''
        raise PublicAccessBlocked('challenge')
    assert observe_profile(PROFILE,fetch)=={'status':'blocked'}
    assert len(calls)==2
def test_actual_profile_job_share_unshare():
    with tempfile.TemporaryDirectory() as d:
        clock=200000
        jobs=Jobs(Path(d)/'q.sqlite',lambda:clock)
        job=jobs.enqueue('admin1',{'url':PROFILE,'confirmPublic':True})
        claim=jobs.claim()
        r={'status':'observed','observations':[{'url':URL,'title':'Cooling fitness towel','observedAt':clock,'htmlSha256':'a'*64,'views':17}]}
        with pytest.raises(JobError):jobs.complete({**claim,**r,'observations':[dict(r['observations'][0],url=URL.replace('@demo','@other'))]})
        assert jobs.complete({**claim,**r})['result']['observations'][0]['url']==URL
        assert jobs.public_observations()==[]
        share={'id':job['id'],'videoUrl':URL,'category':'Sport & Fitness','productLabel':'Cooling fitness towel','confirmShare':True}
        with pytest.raises(JobError):jobs.share('admin2',share)
        with pytest.raises(JobError):jobs.share('admin1',{**share,'confirmShare':False})
        with pytest.raises(JobError):jobs.share('admin1',{**share,'videoUrl':URL+'9'})
        jobs.share('admin1',share)
        public=jobs.public_observations()
        assert len(public)==1 and public[0]['productLabel']=='Cooling fitness towel'
        assert public[0]['metricAvailability']['likes'] is False
        assert 'owner' not in public[0] and 'htmlSha256' not in public[0]
        assert jobs.list('admin1')[0]['sharedObservations'][0]['category']=='Sport & Fitness'
        compact=snapshot([],[],{},public)
        assert compact['videos']==public
        assert jobs.unshare('admin2',share)['removed'] is False
        assert jobs.unshare('admin1',share)['removed'] is True
        assert jobs.public_observations()==[]
def test_snapshot_refuses_guessed_url_and_no_media_or_comments():
    video={'id':VID,'url':URL,'title':'Cooling fitness towel','comments':[{'secret':'never disclose'}],'thumbnailUrl':'https://example.test/secret','views':12,'metricAvailability':{'views':True}}
    assert snapshot([video],[{'video_id':VID}],{})['videos']==[]
    result=snapshot([video],[{'video_id':VID,'video_url':URL}],{})['videos'][0]
    assert result['url']==URL and result['views']==12 and result['likes'] is None
    assert 'comments' not in result and 'thumbnailUrl' not in result
def test_worker_wall_clock_termination():
    # A spawn with zero allowance must terminate even when no response arrives.
    # Invalid source means the child could also complete quickly; both are safe.
    assert bounded_observation('https://invalid.example/',seconds=0)=={'status':'unavailable'}
