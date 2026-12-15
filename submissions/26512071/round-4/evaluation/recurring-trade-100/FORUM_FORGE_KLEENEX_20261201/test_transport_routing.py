"""Staged decision_transport_launch: forum ops route only for POST + empty body + no query; loopback+app-key unchanged."""
import asyncio, importlib.util, json, sys, types, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT.parents[2] / 'scripts' / 'round4'), str(ROOT)]
spec = importlib.util.spec_from_file_location('dtl_staged', HERE / 'staged' / 'decision_transport_launch.py')
dtl = importlib.util.module_from_spec(spec); spec.loader.exec_module(dtl)


class Svc:
    def __init__(self): self.calls = []
    def forum(self, op): self.calls.append(op); return 200, {'ok': True, 'op': op}


def call(layer, path, method='POST', body=b'', query=b'', cookie='miniapp_access=K'):
    scope = {'type': 'http', 'path': path, 'method': method, 'query_string': query, 'client': ('127.0.0.1', 5),
             'server': ('127.0.0.1', 18840), 'headers': [(b'host', b'127.0.0.1:18840'), (b'cookie', cookie.encode()),
                                                         (b'x-owner-decision', b'1')]}
    msgs = [{'type': 'http.request', 'body': body, 'more_body': False}]
    sent = []
    async def receive(): return msgs.pop(0) if msgs else {'type': 'http.request', 'body': b''}
    async def send(m): sent.append(m)
    asyncio.run(layer(scope, receive, send))
    st = next(m['status'] for m in sent if m['type'] == 'http.response.start')
    return st, json.loads(b''.join(m.get('body', b'') for m in sent if m['type'] == 'http.response.body') or b'{}')


class Routing(unittest.TestCase):
    def test_forum_ops(self):
        svc = Svc(); inner = lambda *a: None
        layer = dtl.OwnedDecisionLayer(inner, svc, 'K', 18840)
        self.assertEqual(call(layer, dtl.PREFIX + 'forum-forge'), (200, {'ok': True, 'op': 'forge'}))
        self.assertEqual(call(layer, dtl.PREFIX + 'forum-announce'), (200, {'ok': True, 'op': 'announce'}))
        self.assertNotEqual(call(layer, dtl.PREFIX + 'forum-forge', body=b'{"text":"x"}')[0], 200)
        self.assertNotEqual(call(layer, dtl.PREFIX + 'forum-forge', query=b'a=1')[0], 200)
        self.assertNotEqual(call(layer, dtl.PREFIX + 'forum-forge', method='GET')[0], 200)
        self.assertEqual(call(layer, dtl.PREFIX + 'forum-forge', cookie='miniapp_access=wrong')[0], 403)
        self.assertEqual(svc.calls, ['forge', 'announce'])


if __name__ == '__main__':
    unittest.main()
