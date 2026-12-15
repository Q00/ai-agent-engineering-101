"""Independent audit of the ACTUAL market-forged read-only demand_read@2 (exact installed bytes, real SDK Kit,
testing=False, fake market HTTP). Read-only: no wallet, no writes."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]
import forge_runner
import httpx

SRC = (ROOT/'tools/demand_read/logic.py').read_bytes()


class R:
    def __init__(self, body, code=200):
        self.body, self.status_code = body, code

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code != 200:
            raise httpx.HTTPError('status')


class DemandReadTests(unittest.TestCase):
    def run_tool(self, args, forum=None, catalog=None):
        seen = []

        def get(url, params=None, headers=None, timeout=None):
            seen.append((url.rsplit('/', 1)[-1], params, headers))
            return R(forum if url.endswith('/api/forum') else catalog)
        ns = {}
        exec(compile(SRC, 'demand_read', 'exec'), ns)
        k = forge_runner.Kit({'market': 'https://market.ourolabs.ai', 'tokens': {'shop': 'S', 'buyer': 'B'}},
                             {'identity': ['shop', 'buyer']}, False)
        with patch.object(httpx, 'get', get):
            return ns['run'](args, k), seen

    def test_v2_post_exact_id_with_thread_replies_read_only(self):
        rows = {'posts': [{'id': 4373, 'text': '계란 20구'}, {'id': 4374, 'thread': 4373, 'text': '답글'},
                          {'id': 4360, 'text': '키친타월'}]}
        out, seen = self.run_tool({'mode': 'post', 'post_id': 4373}, forum=rows)
        self.assertEqual((out['post']['id'], [r['id'] for r in out['replies_in_page']], out['replies_complete']),
                         (4373, [4374], False))
        self.assertEqual(seen, [('forum', {'since': 4372, 'limit': 100}, {'authorization': 'Bearer S'})])
        for bad in ('4373', True, 0):
            self.assertEqual(self.run_tool({'mode': 'post', 'post_id': bad}, forum=rows)[0]['error'], 'invalid_post_id')
        self.assertEqual(self.run_tool({'mode': 'post', 'post_id': 9}, forum=rows)[0]['error'], 'not_found')

    def test_v2_catalog_fields_only_and_shapes(self):
        rows = [{'sku': f'G{i:08x}', 'name': f'계란 {i}구', 'kind': 'food', 'list_price': 1000 + i, 'category': '식품',
                 'cost': 1, 'secret': 'x'} for i in range(7)]
        for body in (rows, {'items': rows}, {'products': rows}):
            out, seen = self.run_tool({'mode': 'catalog', 'query': ['계란']}, catalog=body)
            self.assertEqual(set(out['items'][0]), {'sku', 'name', 'kind', 'list_price', 'category'})
            self.assertEqual(out['total_matches'], 7)
        for bad in ({'mode': 'catalog', 'query': ['a'] * 6}, {'mode': 'catalog', 'query': ['']}, {'mode': 'x'}, []):
            self.assertIn('error', self.run_tool(bad, catalog=rows)[0])

    def test_finding_R2_v2_dropped_bounds(self):
        """FINDING (not a pass of the requested contract): v2 returns ALL matches and full post bodies, with no
        5-item cap / truncation flag, so a broad query can again exceed the 6000-char observation clip."""
        rows = [{'sku': f'G{i:08x}', 'name': '계란 ' + 'x' * 100, 'kind': 'food', 'list_price': 1, 'category': '식품'}
                for i in range(60)]
        out, _ = self.run_tool({'mode': 'catalog', 'query': ['계란']}, catalog=rows)
        self.assertEqual((len(out['items']), 'truncated' in out), (60, False))
        self.assertGreater(len(json.dumps(out, ensure_ascii=False)), 6000)

if __name__ == '__main__':
    unittest.main()
