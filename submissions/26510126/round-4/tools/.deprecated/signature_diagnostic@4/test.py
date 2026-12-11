from types import SimpleNamespace
from unittest.mock import Mock,patch
import base64

def test(run,kit):
 k=SimpleNamespace(canon=lambda x:b'{}',sign=lambda x,r:base64.b64encode(b'\x01'*64+b'\x1b').decode(),address=lambda r:'0x'+'12'*20)
 h=Mock();h.json.return_value={'result':'0x'+'ab'*32};b=Mock();b.json.return_value={'result':'0x'+'00'*12+'12'*20}
 with patch('httpx.post',side_effect=[h]*6+[b]*5):assert run({},k)['matches']['personal']
