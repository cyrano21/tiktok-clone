"""Authenticated local worker for Orky. Run on an authorized local computer.
Uses normal public HTML or public Atom feeds only; no cookies, videos, retries on access restrictions.
"""
import argparse
import hashlib
import json
import multiprocessing
import os
import time
import urllib.request
from urllib.parse import urlsplit,urljoin
from youtube_public_atom import youtube_channel,observe_youtube_channel
from public_metadata import (PublicAccessBlocked, NoRedirect, exact_tiktok_url,
                             MetadataHTML, _script_items, _item_row, read_public_html)


def _public_item(item):
    return not any(item.get(k) is True for k in ('privateItem','secret','friendsOnly','isPrivate','isDeleted')) and item.get('privacyLevel') in (None,0,'public')


def _evidence(item,user,url,html):
    if not _public_item(item):return None
    row=_item_row(item,user,'')
    if not row or row.get('url')!=url:return None
    fields={k:row.get(k) for k in ('title','views','likes','comments','shares','saves','duration')}
    return {**fields,'url':url,'observedAt':int(time.time()),'htmlSha256':hashlib.sha256(html.encode()).hexdigest()}


def observe(url, fetch=read_public_html):
    if exact_tiktok_url(url,video=True)!=url: return {'status':'unavailable'}
    try:
        html,_=fetch(url,timeout=10)
        page=MetadataHTML();page.feed(html)
        user, vid=url.split('/@')[1].split('/video/')
        for item in _script_items(page):
            if str(item.get('id'))!=vid:continue
            if not _public_item(item):return {'status':'blocked'}
            evidence=_evidence(item,user,url,html)
            if evidence:return {'status':'observed','evidence':evidence}
        return {'status':'unavailable'}
    except PublicAccessBlocked:return {'status':'blocked'}
    except Exception:return {'status':'unavailable'}


def observe_profile(url,fetch=read_public_html):
    if exact_tiktok_url(url)!=url:return {'status':'unavailable'}
    try:
        html,_=fetch(url,timeout=8)
        page=MetadataHTML();page.feed(html)
        username=url.split('/@')[-1]
        observations={}
        for item in _script_items(page):
            row=_item_row(item,username,'')
            if not row or not _public_item(item):continue
            evidence=_evidence(item,username,row['url'],html)
            if evidence:observations[evidence['url']]=evidence
            if len(observations)>=5:break
        remaining=2
        for href in page.links:
            if len(observations)>=5 or remaining<=0:break
            candidate=exact_tiktok_url(urljoin(url,href),username=username,video=True)
            if not candidate or candidate in observations:continue
            remaining-=1
            result=observe(candidate,fetch)
            if result['status']=='blocked':return {'status':'blocked'}
            if result['status']=='observed':observations[candidate]=result['evidence']
        return {'status':'observed','observations':list(observations.values())[:5]} if observations else {'status':'unavailable'}
    except PublicAccessBlocked:return {'status':'blocked'}
    except Exception:return {'status':'unavailable'}


def _observe_child(connection,url):
    try:
        connection.send(observe_youtube_channel(url) if youtube_channel(url) else observe_profile(url) if exact_tiktok_url(url) else observe(url))
    finally:connection.close()


def bounded_observation(url,seconds=40):
    """Kill a slow source request before its 90-second server lease expires."""
    ctx=multiprocessing.get_context("spawn")
    recv,send=ctx.Pipe(duplex=False)
    process=ctx.Process(target=_observe_child,args=(send,url),daemon=True)
    process.start();send.close()
    try:
        if recv.poll(seconds):
            try:return recv.recv()
            except EOFError:return {'status':'unavailable'}
        return {'status':'unavailable'}
    finally:
        recv.close()
        process.join(0.2)
        if process.is_alive():process.terminate();process.join(1)
        if process.is_alive():process.kill();process.join(1)
        process.close()


class Client:
    def __init__(self, base, secret):
        p=urlsplit(base)
        local_http=(os.environ.get('ORKY_LOCAL_AGENT_ALLOW_LOOPBACK_HTTP')=='1' and p.scheme=='http' and p.hostname in ('127.0.0.1','::1') and p.port is not None)
        if (p.scheme!='https' and not local_http) or not p.hostname or p.username or p.password or p.query or p.fragment or p.path not in ('','/'):
            raise ValueError('HTTPS Orky origin required (explicit loopback HTTP only for local development)')
        if len(secret)<32:raise ValueError('Worker token required')
        self.base,self.secret=base.rstrip('/'),secret

    def request(self, action, body):
        req=urllib.request.Request(self.base+'/api/scraper/local-jobs/'+action,json.dumps(body).encode(),{'Authorization':'Bearer '+self.secret,'Content-Type':'application/json'},method='POST')
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as res:
            return json.loads(res.read(65537))['data']

    def tick(self):
        job=self.request('claim',{})
        if not job:return 'idle'
        result=bounded_observation(job['url'])
        self.request('complete',{'id':job['id'],'lease':job['lease'],**result})
        return result['status']


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--once',action='store_true')
    args=parser.parse_args()
    client=Client(os.environ['ORKY_LOCAL_AGENT_ORIGIN'],os.environ['ORKY_LOCAL_AGENT_TOKEN'])
    while True:
        try: print('Orky local worker:',client.tick(),flush=True)
        except Exception as exc: print('Orky local worker unavailable:',type(exc).__name__,flush=True)
        if args.once:return
        time.sleep(30)


if __name__=='__main__':main()
