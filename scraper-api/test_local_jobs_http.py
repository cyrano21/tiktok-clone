import json
import os
import tempfile
import threading
import unittest
import urllib.request
from urllib.error import HTTPError
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import api_server

class BoundaryTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.secret='test-secret-not-a-real-credential-1234'
        self.patches=[patch.object(api_server,'SCRAPER_INTERNAL_SECRET',self.secret),patch.object(api_server,'DATA_DIR',Path(self.temp.name)),patch.dict(os.environ,{'ORKY_LOCAL_AGENT_ENABLED':'1'})]
        for p in self.patches:p.start()
        self.server=ThreadingHTTPServer(('127.0.0.1',0),api_server.ScraperAPI)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
        for p in reversed(self.patches):p.stop()
        self.temp.cleanup()
    def req(self,action,role='admin',owner='owner1',body=None,secret=True):
        headers={'X-Orky-Job-Role':role,'X-Orky-Job-Owner':owner}
        if secret:headers['X-Scraper-Internal-Secret']=self.secret
        req=urllib.request.Request('http://127.0.0.1:'+str(self.server.server_port)+'/api/local-jobs/'+action,headers=headers,data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req,timeout=3) as res:return res.status,json.loads(res.read())
        except HTTPError as e:
            with e:return e.code,json.loads(e.read())
    def test_internal_boundaries(self):
        self.assertEqual(401,self.req('list',secret=False)[0])
        self.assertEqual(403,self.req('list',role='worker')[0])
        self.assertEqual(403,self.req('claim',body={})[0])
        self.assertEqual(400,self.req('enqueue',body={'url':'https://example.com','confirmPublic':True})[0])
        status,data=self.req('enqueue',body={'url':'https://www.tiktok.com/@demo/video/123456789012345','confirmPublic':True})
        self.assertEqual(200,status)
        self.assertEqual([],self.req('list',owner='owner2')[1]['data'])
        self.assertEqual(1,len(self.req('list')[1]['data']))
        self.assertEqual(data['data']['id'],self.req('claim',role='worker',body={})[1]['data']['id'])
        with patch.dict(os.environ,{'ORKY_LOCAL_AGENT_ENABLED':'0'}):self.assertEqual(503,self.req('list')[0])
if __name__=='__main__':unittest.main()
