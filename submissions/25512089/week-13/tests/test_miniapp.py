import json,tempfile,threading,unittest,urllib.request
from pathlib import Path
from miniapp import make_server
from verify_trade import replay
class MiniAppTest(unittest.TestCase):
    def test_http_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'trade.jsonl'; r=Path(d)/'recorder.jsonl'; s=make_server(0,p,r); t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
            base=f'http://127.0.0.1:{s.server_port}'
            def post(path,data):
                with urllib.request.urlopen(urllib.request.Request(base+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json'}),timeout=5) as res:return json.load(res)
            try:
                with urllib.request.urlopen(base,timeout=5) as res:self.assertIn(b'Mock trade',res.read())
                n=post('/negotiate',{'seller':'chanarun','budget':10000}); self.assertEqual(n['decision'],'auto'); self.assertEqual(post('/pay',{'id':n['id'],'approval':None})['state'],'settled'); self.assertEqual(post('/refund',{'id':n['id']})['state'],'refunded');self.assertEqual(replay(p)[n['id']],'refunded'); self.assertEqual(len(r.read_text().splitlines()),3)
            finally:s.shutdown();t.join();s.server_close()
