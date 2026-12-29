"""Private observation queue; never writes catalogue, feed, or media."""
import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from public_metadata import exact_tiktok_url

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
            con.execute("BEGIN IMMEDIATE")
            now = int(self.clock())
            con.execute("UPDATE jobs SET status='expired', lease=NULL WHERE status='running' AND expires<=?",(now,))
            con.execute("UPDATE jobs SET status='expired' WHERE status='queued' AND created<=?",(now-3600,))
            con.execute("DELETE FROM jobs WHERE created<?",(now-30*86400,))
            yield con, now
            con.commit()
        finally:
            con.close()

    def enqueue(self, owner, body):
        url = exact_tiktok_url(body.get('url'),video=True)
        if not url or body.get('confirmPublic') is not True:
            raise JobError('Exact public TikTok video and confirmation required')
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
            return [self.view(r) for r in con.execute("SELECT * FROM jobs WHERE owner=? ORDER BY created DESC LIMIT 30",(owner,))]

    def claim(self):
        with self.tx() as (con, now):
            if con.execute("SELECT 1 FROM jobs WHERE status='running'").fetchone(): return None
            # A challenge stops the whole platform for a day, not merely the job.
            if con.execute("SELECT 1 FROM jobs WHERE status='blocked' AND expires>?",(now-86400,)).fetchone(): return None
            row=con.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created,id LIMIT 1").fetchone()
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
            result={'source':'local_agent_public_html','sourceUrl':row['url'],'receivedAt':now}
            if status=='observed':
                evidence=body.get('evidence')
                if not isinstance(evidence,dict) or evidence.get('url')!=row['url'] or not isinstance(evidence.get('title'),str) or not evidence['title'].strip() or len(evidence['title'])>2000:
                    raise JobError('Exact video source and observed title required')
                if not re.fullmatch(r'[0-9a-f]{64}',str(evidence.get('htmlSha256',''))):
                    raise JobError('Source fingerprint required')
                observed=evidence.get('observedAt')
                if not isinstance(observed,int) or isinstance(observed,bool) or not row['created']-10<=observed<=now+10:
                    raise JobError('Observation time invalid')
                result.update(title=evidence['title'],htmlSha256=evidence['htmlSha256'],observedAt=observed)
                for key in METRICS:
                    val=evidence.get(key)
                    if val is not None and (not isinstance(val,int) or isinstance(val,bool) or not 0<=val<=10**16):
                        raise JobError('Invalid observed metric')
                    result[key]=val
            con.execute("UPDATE jobs SET status=?,lease=NULL,expires=?,result=? WHERE id=?",(status,now,json.dumps(result),jid))
            return self.view(con.execute("SELECT * FROM jobs WHERE id=?",(jid,)).fetchone())

    def associate(self, owner, body, lookup):
        jid, product = body.get('id'),body.get('productId')
        if not isinstance(jid,str) or not ID.fullmatch(jid) or not isinstance(product,str) or not ID.fullmatch(product) or body.get('confirmIdentity') is not True:
            raise JobError('Confirm exact product identity')
        with self.tx() as (con, _):
            row=con.execute("SELECT * FROM jobs WHERE id=? AND owner=? AND status='observed'",(jid,owner)).fetchone()
            if not row:raise JobError('Observed candidate not found',404)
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
