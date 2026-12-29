import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from local_jobs import Jobs, JobError
from local_agent_worker import observe
from public_metadata import PublicAccessBlocked

URL='https://www.tiktok.com/@demo/video/123456789012345'
class QueueTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.now=200000
        self.jobs=Jobs(Path(self.temp.name)/'q.sqlite',lambda:self.now)
        self.body={'url':URL,'confirmPublic':True}
    def tearDown(self):self.temp.cleanup()
    def test_scope_and_idempotency(self):
        first=self.jobs.enqueue('admin1',self.body)
        self.assertEqual(first,self.jobs.enqueue('admin1',self.body))
        self.assertEqual([],self.jobs.list('admin2'))
        with self.assertRaises(JobError):self.jobs.enqueue('admin2',self.body)
        with self.assertRaises(JobError):self.jobs.enqueue('admin1',{'url':'https://evil.example/','confirmPublic':True})
    def test_single_atomic_claim_and_expiry(self):
        self.jobs.enqueue('admin1',self.body)
        result=[]
        threads=[threading.Thread(target=lambda:result.append(self.jobs.claim())) for _ in range(5)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(1,len([r for r in result if r]))
        claimed=next(r for r in result if r)
        self.now+=91
        self.assertIsNone(self.jobs.claim())
        with self.assertRaises(JobError):self.jobs.complete({**claimed,'status':'blocked'})
        self.assertEqual('expired',self.jobs.list('admin1')[0]['status'])
    def test_result_scope_association(self):
        job=self.jobs.enqueue('admin1',self.body)
        claim=self.jobs.claim()
        body={**claim,'status':'observed','evidence':{'url':URL,'title':'Exact observed caption','htmlSha256':'a'*64,'observedAt':self.now,'views':0}}
        with self.assertRaises(JobError):self.jobs.complete({**body,'evidence':{**body['evidence'],'url':URL+'1'}})
        with self.assertRaises(JobError):self.jobs.complete({**body,'evidence':{**body['evidence'],'views':True}})
        row=self.jobs.complete(body)
        self.assertEqual(0,row['result']['views'])
        self.assertIsNone(row['result']['likes'])
        with self.assertRaises(JobError):self.jobs.complete(body)
        assoc={'id':job['id'],'productId':'exact-product','confirmIdentity':True}
        with self.assertRaises(JobError):self.jobs.associate('admin2',assoc,lambda p:p)
        with self.assertRaises(JobError):self.jobs.associate('admin1',assoc,lambda p:None)
        self.assertEqual('candidate_private',self.jobs.associate('admin1',assoc,lambda p:p)['product']['status'])
    def test_challenge_platform_cooldown(self):
        self.jobs.enqueue('admin1',self.body)
        claim=self.jobs.claim()
        self.jobs.complete({**claim,'status':'blocked'})
        self.jobs.enqueue('admin1',{'url':URL+'1','confirmPublic':True})
        self.assertIsNone(self.jobs.claim())
        self.now+=86401
        self.jobs.enqueue('admin1',self.body)
        self.assertIsNotNone(self.jobs.claim())
    def test_queue_bound(self):
        for i in range(5):self.jobs.enqueue('a',{'url':URL+str(i),'confirmPublic':True})
        with self.assertRaises(JobError): self.jobs.enqueue('a',{'url':URL+'9','confirmPublic':True})
class ObservationTest(unittest.TestCase):
    def fixture(self,private=False):
        item={'id':URL.rsplit('/',1)[1],'author':'demo','desc':'Observed fixture','privateItem':private,'stats':{'playCount':17}}
        return '<script id="SIGI_STATE">'+json.dumps({'ItemModule':{'a':item}})+'</script>'
    def test_exact_and_no_media(self):
        result=observe(URL,lambda *a,**k:(self.fixture(),''))
        self.assertEqual('observed',result['status'])
        self.assertEqual(17,result['evidence']['views'])
        self.assertIsNone(result['evidence']['likes'])
        self.assertNotIn('video',result['evidence'])
        self.assertEqual('unavailable',observe(URL+'1',lambda *a,**k:(self.fixture(),''))['status'])
        self.assertEqual('blocked',observe(URL,lambda *a,**k:(self.fixture(True),''))['status'])
    def test_challenge_stops_single_read(self):
        calls=[]
        def challenge(*a,**k):
            calls.append(a)
            raise PublicAccessBlocked()
        self.assertEqual('blocked',observe(URL,challenge)['status'])
        self.assertEqual(1,len(calls))
if __name__=='__main__':unittest.main()
