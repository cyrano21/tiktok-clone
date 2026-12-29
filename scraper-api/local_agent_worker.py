"""Authenticated local worker for Orky. Run on an authorized local computer.
Uses normal public HTML only; no cookies, videos, retries on access restrictions.
"""
import argparse
import hashlib
import json
import os
import time
import urllib.request
from urllib.parse import urlsplit
from public_metadata import (PublicAccessBlocked, NoRedirect, exact_tiktok_url,
                             MetadataHTML, _script_items, _item_row, read_public_html)


def observe(url, fetch=read_public_html):
    if exact_tiktok_url(url,video=True)!=url: return {'status':'unavailable'}
    try:
        html,_=fetch(url,timeout=10)
        page=MetadataHTML()
        page.feed(html)
        user, vid=url.split('/@')[1].split('/video/')
        for item in _script_items(page):
            if str(item.get('id'))!=vid:continue
            # Explicitly private, friends-only or removed content must not enter this queue.
            if any(item.get(k) is True for k in ('privateItem','secret','friendsOnly','isPrivate','isDeleted')) or item.get('privacyLevel') not in (None,0,'public'):
                return {'status':'blocked'}
            row=_item_row(item,user,'')
            if not row:continue
            fields={k:row.get(k) for k in ('title','views','likes','comments','shares','saves','duration')}
            return {'status':'observed','evidence':{**fields,'url':url,'observedAt':int(time.time()),'htmlSha256':hashlib.sha256(html.encode()).hexdigest()}}
        return {'status':'unavailable'}
    except PublicAccessBlocked:
        return {'status':'blocked'}
    except Exception:
        return {'status':'unavailable'}


class Client:
    def __init__(self, base, secret):
        p=urlsplit(base)
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.query or p.fragment or p.path not in ('','/'):
            raise ValueError('HTTPS Orky origin required')
        if len(secret)<32:raise ValueError('Worker token required')
        self.base,self.secret=base.rstrip('/'),secret

    def request(self, action, body):
        req=urllib.request.Request(self.base+'/api/scraper/local-jobs/'+action,json.dumps(body).encode(),{'Authorization':'Bearer '+self.secret,'Content-Type':'application/json'},method='POST')
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as res:
            return json.loads(res.read(65537))['data']

    def tick(self):
        job=self.request('claim',{})
        if not job:return 'idle'
        result=observe(job['url'])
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
