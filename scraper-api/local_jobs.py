"""Private observation queue; never writes catalogue, feed, or media."""
import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from public_metadata import exact_tiktok_url
from product_trend_observations import CATEGORIES
from youtube_public_atom import canonical_channel,canonical_video,youtube_channel,youtube_video
from datetime import datetime,timezone

ID = re.compile(r'^[A-Za-z0-9_-]{1,128}$')
STATES = ('observed', 'blocked', 'unavailable')
METRICS = ('views','likes','comments','shares','saves','duration')


class JobError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Jobs:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = path, clock

    @contextmanager
    def tx(self):
        con = sqlite3.connect(self.path, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            con.execute("""CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY, owner TEXT NOT NULL, url TEXT NOT NULL,
              created INTEGER NOT NULL, status TEXT NOT NULL,
              lease TEXT, expires INTEGER, result TEXT, product TEXT)""")
            con.execute("""CREATE TABLE IF NOT EXISTS shared_trend_observations (
                job TEXT NOT NULL, owner TEXT NOT NULL, url TEXT NOT NULL,
                category TEXT NOT NULL, product_label TEXT NOT NULL DEFAULT '', shared_at INTEGER NOT NULL,
                PRIMARY KEY(job,url))""")
            con.execute("BEGIN IMMEDIATE")
            if "product_label" not in {r[1] for r in con.execute("PRAGMA table_info(shared_trend_observations)")}:con.execute("ALTER TABLE shared_trend_observations ADD COLUMN product_label TEXT NOT NULL DEFAULT ''")
            now = int(self.clock())
            con.execute("UPDATE jobs SET status='expired', lease=NULL WHERE status='running' AND expires<=?",(now,))
            con.execute("UPDATE jobs SET status='expired' WHERE status='queued' AND created<=?",(now-3600,))
            con.execute("DELETE FROM jobs WHERE created<?",(now-30*86400,))
            con.execute("DELETE FROM shared_trend_observations WHERE job NOT IN (SELECT id FROM jobs)")
            yield con, now
            con.commit()
        finally:
            con.close()

    def enqueue(self, owner, body):
        url = exact_tiktok_url(body.get('url'),video=True) or exact_tiktok_url(body.get('url')) or canonical_channel(body.get('url'))
        if not url or body.get('confirmPublic') is not True:
            raise JobError('Exact public TikTok video/profile or YouTube channel and confirmation required')
        with self.tx() as (con, now):
            prior = con.execute("SELECT * FROM jobs WHERE owner=? AND url=? AND created>? ORDER BY created DESC LIMIT 1",(owner,url,now-86400)).fetchone()
            if prior: return self.view(prior)
            if con.execute("SELECT count(*) FROM jobs WHERE created>?",(now-86400,)).fetchone()[0]>=20:
                raise JobError('Daily queue limit reached',429)
            if con.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]>=5:
                raise JobError('Queue full',429)
            if con.execute("SELECT 1 FROM jobs WHERE url=? AND created>?",(url,now-86400)).fetchone():
                raise JobError('Source already requested today',409)
            jid=secrets.token_hex(16)
            con.execute("INSERT INTO jobs(id,owner,url,created,status) VALUES(?,?,?,?,'queued')",(jid,owner,url,now))
            return self.view(con.execute("SELECT * FROM jobs WHERE id=?",(jid,)).fetchone())

    def list(self, owner):
        with self.tx() as (con, _):
            rows=[]
            for row in con.execute("SELECT * FROM jobs WHERE owner=? ORDER BY created DESC LIMIT 30",(owner,)):
                view=self.view(row)
                view['sharedObservations']=[{'url':r['url'],'category':r['category'],'productLabel':r['product_label']} for r in con.execute("SELECT url,category,product_label FROM shared_trend_observations WHERE job=? AND owner=?",(row['id'],owner))]
                rows.append(view)
            return rows

    def claim(self):
        with self.tx() as (con, now):
            if con.execute("SELECT 1 FROM jobs WHERE status='running'").fetchone(): return None
            # A challenge stops that platform for a day, not the independent
            # public Atom lane or any other legitimate provider.
            blocked={"youtube" if youtube_channel(r["url"]) else "tiktok" for r in con.execute("SELECT url FROM jobs WHERE status='blocked' AND expires>?",(now-86400,))}
            row=next((r for r in con.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created,id") if ("youtube" if youtube_channel(r["url"]) else "tiktok") not in blocked),None)
            if not row:return None
            lease=secrets.token_hex(32)
            digest=hashlib.sha256(lease.encode()).hexdigest()
            con.execute("UPDATE jobs SET status='running',lease=?,expires=? WHERE id=?",(digest,now+90,row['id']))
            return {'id':row['id'],'url':row['url'],'lease':lease,'leaseUntil':now+90}

    def complete(self, body):
        jid, lease, status = body.get('id'),body.get('lease'),body.get('status')
        if not isinstance(jid,str) or not ID.fullmatch(jid) or not isinstance(lease,str) or len(lease)!=64 or status not in STATES:
            raise JobError('Invalid result')
        with self.tx() as (con, now):
            row=con.execute("SELECT * FROM jobs WHERE id=?",(jid,)).fetchone()
            digest=hashlib.sha256(lease.encode()).hexdigest()
            if not row or row['lease']!=digest or row['status']!='running':raise JobError('Invalid or expired lease',409)
            result={'source':'youtube_public_atom' if youtube_channel(row['url']) else 'local_agent_public_html','sourceUrl':row['url'],'receivedAt':now}
            if status=='observed':
                profile=exact_tiktok_url(row['url']) or canonical_channel(row['url'])
                if profile:
                    observations=body.get('observations')
                    if not isinstance(observations,list) or not 1<=len(observations)<=5:raise JobError('Bounded profile observations required')
                    validated=[self.validate_evidence(item,row,now,profile) for item in observations]
                    if len({item['url'] for item in validated})!=len(validated):raise JobError('Duplicate video observation')
                    result['observations']=validated
                else:
                    evidence=self.validate_evidence(body.get('evidence'),row,now,None)
                    result.update({k:v for k,v in evidence.items() if k!='url'})
            con.execute("UPDATE jobs SET status=?,lease=NULL,expires=?,result=? WHERE id=?",(status,now,json.dumps(result),jid))
            return self.view(con.execute("SELECT * FROM jobs WHERE id=?",(jid,)).fetchone())

    @staticmethod
    def validate_evidence(evidence,row,now,profile):
        if not isinstance(evidence,dict) or not isinstance(evidence.get('title'),str) or not evidence['title'].strip() or len(evidence['title'])>2000:
            raise JobError('Exact video source and observed title required')
        yt_channel=youtube_channel(profile)
        if yt_channel:
            url=canonical_video(evidence.get('url'))
            if not url or evidence.get('channelId')!=yt_channel:raise JobError('Exact YouTube channel/video required')
        else:
            url=exact_tiktok_url(evidence.get('url'),video=True)
            if not url or evidence.get('url')!=url or (profile and not exact_tiktok_url(url,username=profile.split('/@')[-1],video=True)) or (not profile and url!=row['url']):
                raise JobError('Exact video source required')
        if not re.fullmatch(r'[0-9a-f]{64}',str(evidence.get('htmlSha256',''))):raise JobError('Source fingerprint required')
        observed=evidence.get('observedAt')
        if not isinstance(observed,int) or isinstance(observed,bool) or not row['created']-10<=observed<=now+10:raise JobError('Observation time invalid')
        result={'url':url,'title':evidence['title'],'htmlSha256':evidence['htmlSha256'],'observedAt':observed}
        if yt_channel:
            published=evidence.get('publishedAt')
            if not isinstance(published,int) or isinstance(published,bool) or not 0<=published<=observed:raise JobError('Exact publication time required')
            result.update(channelId=yt_channel,publishedAt=published,sourcePlatform='youtube')
            if any(evidence.get(key) is not None for key in ('likes','comments','shares','saves','duration')):raise JobError('Metric not exposed by YouTube Atom')
        for key in METRICS:
            val=evidence.get(key)
            if val is not None and (not isinstance(val,int) or isinstance(val,bool) or not 0<=val<=10**16):raise JobError('Invalid observed metric')
            result[key]=val
        return result

    @staticmethod
    def observations(row):
        result=json.loads(row['result'] or '{}')
        return result.get('observations') or ([{**result,'url':row['url']}] if result.get('title') else [])

    def share(self, owner, body):
        jid,url,category=body.get('id'),body.get('videoUrl'),body.get('category')
        label=body.get('productLabel')
        if not isinstance(jid,str) or not ID.fullmatch(jid) or category not in CATEGORIES or not isinstance(label,str) or not 3<=len(label.strip())<=120 or body.get('confirmShare') is not True:
            raise JobError('Explicit metadata sharing and category required')
        with self.tx() as (con,now):
            row=con.execute("SELECT * FROM jobs WHERE id=? AND owner=? AND status='observed'",(jid,owner)).fetchone()
            if not row:raise JobError('Observed candidate not found',404)
            matches=[r for r in self.observations(row) if r.get('url')==url and now-7*86400<=r.get('observedAt',0)<=now]
            if len(matches)!=1:raise JobError('Exact recent public observation required',409)
            con.execute("INSERT INTO shared_trend_observations(job,owner,url,category,product_label,shared_at) VALUES(?,?,?,?,?,?) ON CONFLICT(job,url) DO UPDATE SET category=excluded.category,product_label=excluded.product_label,shared_at=excluded.shared_at",(jid,owner,url,category,label.strip(),now))
            return {'id':jid,'videoUrl':url,'category':category,'productLabel':label.strip(),'status':'metadata_shared'}

    def unshare(self, owner, body):
        if not isinstance(body.get('id'),str) or not ID.fullmatch(body['id']) or not (exact_tiktok_url(body.get('videoUrl'),video=True) or canonical_video(body.get('videoUrl'))):raise JobError('Exact shared observation required')
        with self.tx() as (con,_):
            removed=con.execute("DELETE FROM shared_trend_observations WHERE job=? AND owner=? AND url=?",(body.get('id'),owner,body.get('videoUrl'))).rowcount
            return {'removed':removed==1}

    def public_observations(self):
        con=sqlite3.connect(f"file:{self.path}?mode=ro",uri=True,timeout=0.3)
        con.row_factory=sqlite3.Row
        try:
            now=int(self.clock())
            rows=con.execute("SELECT j.*,s.url AS selected_url,s.category,s.product_label FROM shared_trend_observations s JOIN jobs j ON s.job=j.id AND s.owner=j.owner WHERE j.status='observed' ORDER BY s.shared_at DESC LIMIT 200").fetchall()
            results=[]
            for row in rows:
                for obs in self.observations(row):
                    ts=obs.get('observedAt',0)
                    if obs.get('url')!=row['selected_url'] or not now-7*86400<=ts<=now:continue
                    url=obs['url']
                    yt_vid=youtube_video(url)
                    youtube=bool(yt_vid and obs.get('sourcePlatform')=='youtube' and obs.get('channelId')==youtube_channel(row['url']))
                    if yt_vid and not youtube:continue
                    public_dates={'sourcePlatform':'youtube','publishedAt':datetime.fromtimestamp(obs['publishedAt'],timezone.utc).isoformat().replace('+00:00','Z')} if youtube else {}
                    results.append({'id':yt_vid if youtube else url.rsplit('/',1)[1],'url':url,'title':obs['title'][:500],'observedAt':datetime.fromtimestamp(ts,timezone.utc).isoformat().replace('+00:00','Z'),**public_dates,
                        'observationSource':'youtube_public_atom' if youtube else 'local_agent_public_html','sourceIdentityVerified':True,'category':row['category'],'productLabel':row['product_label'],'hashtags':[],
                        'views':obs.get('views'),'likes':obs.get('likes'),'commentCount':obs.get('comments'),'shares':obs.get('shares'),
                        'metricAvailability':{k:obs.get(k) is not None for k in ('views','likes','comments','shares')}})
            return results
        finally:con.close()

    def associate(self, owner, body, lookup):
        jid, product = body.get('id'),body.get('productId')
        if not isinstance(jid,str) or not ID.fullmatch(jid) or not isinstance(product,str) or not ID.fullmatch(product) or body.get('confirmIdentity') is not True:
            raise JobError('Confirm exact product identity')
        with self.tx() as (con, _):
            row=con.execute("SELECT * FROM jobs WHERE id=? AND owner=? AND status='observed'",(jid,owner)).fetchone()
            if not row or not exact_tiktok_url(row['url'],video=True):raise JobError('Observed candidate not found',404)
        item=lookup(product)
        if not item:raise JobError('Published product identity unavailable',409)
        # Candidate only. This is neither a usage licence nor a public association.
        with self.tx() as (con, now):
            con.execute("UPDATE jobs SET product=? WHERE id=? AND owner=? AND status='observed'",(json.dumps({'id':item,'confirmedAt':now,'status':'candidate_private'}),jid,owner))
            row=con.execute("SELECT * FROM jobs WHERE id=? AND owner=?",(jid,owner)).fetchone()
            if not row:raise JobError('Candidate expired',409)
            return self.view(row)

    @staticmethod
    def view(row):
        return {'id':row['id'],'url':row['url'],'createdAt':row['created'],'status':row['status'],'result':json.loads(row['result']) if row['result'] else None,'product':json.loads(row['product']) if row['product'] else None}
