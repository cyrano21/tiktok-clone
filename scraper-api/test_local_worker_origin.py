from unittest.mock import patch
import os
import pytest
from local_agent_worker import Client
def test_local_http_only_explicit_loopback():
    token='x'*40
    with patch.dict(os.environ,{'ORKY_LOCAL_AGENT_ALLOW_LOOPBACK_HTTP':'0'}):
        with pytest.raises(ValueError):Client('http://127.0.0.1:3000',token)
        assert Client('https://orky.test',token).base=='https://orky.test'
    with patch.dict(os.environ,{'ORKY_LOCAL_AGENT_ALLOW_LOOPBACK_HTTP':'1'}):
        assert Client('http://127.0.0.1:3000',token).base=='http://127.0.0.1:3000'
        assert Client('http://[::1]:3000',token).base=='http://[::1]:3000'
        for origin in ['http://10.1.1.1:3000','http://localhost:3000','http://127.0.0.1','http://user@127.0.0.1:3000','http://127.0.0.1:3000/path']:
            with pytest.raises(ValueError):Client(origin,token)
