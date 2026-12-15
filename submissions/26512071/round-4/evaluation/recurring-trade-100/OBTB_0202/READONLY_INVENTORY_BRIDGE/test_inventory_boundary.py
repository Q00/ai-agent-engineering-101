import asyncio, sys, unittest
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import decision_transport_launch as dt
class Svc:
    calls = 0
    def inventory(self): Svc.calls += 1; return 200, {'ok': True}
def call(method='GET', path='inventory', body=b'', qs=b'', client='127.0.0.1', key='K'):
    sent, msgs = [], [{'type': 'http.request', 'body': body, 'more_body': False}]
    scope = {'type': 'http', 'method': method, 'path': dt.PREFIX + path, 'query_string': qs, 'client': (client, 1),
             'headers': [(b'host', b'127.0.0.1:18840'), (b'x-owner-decision', b'1'), (b'cookie', b'miniapp_access=' + key.encode())]}
    async def rcv(): return msgs.pop(0)
    async def snd(m): sent.append(m)
    asyncio.run(dt.OwnedDecisionLayer(None, Svc(), 'K', 18840)(scope, rcv, snd)); return sent[0]['status']
class T(unittest.TestCase):
    def test_boundary(self):
        bad = [call('POST'), call(body=b'{}'), call(qs=b'a=1'), call(path='inventoryx'), call(client='8.8.8.8'), call(key='X')]
        self.assertEqual((Svc.calls, bad), (0, [400, 400, 400, 400, 403, 403])); self.assertEqual(call(), 200); self.assertEqual(Svc.calls, 1)
if __name__ == '__main__': unittest.main()
