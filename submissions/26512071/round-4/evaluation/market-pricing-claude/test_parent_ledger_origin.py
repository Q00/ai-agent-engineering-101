"""Parent regression: negative ledger cursor returns a recent tail on the real API."""
import json, pathlib, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import price_snapshot as ps

class Origin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.rows = [{'seq': i, 'hash': str(i), 'prev': str(i-1), 'kind': 'order'} for i in range(1, 6)]
        self.calls = []
    def fetch(self, url, params):
        after = params['after']; self.calls.append(after)
        if after < 0: return self.rows[-2:]
        return [r for r in self.rows if r['seq'] > after]
    def test_bootstrap_uses_zero_not_negative_recent_tail(self):
        result = ps.collect_ledger(self.root, self.fetch, 'https://market.invalid/api/ledger')
        self.assertEqual(self.calls[0], 0)
        self.assertEqual([r['seq'] for r in result['rows']], list(range(1,6)))
        self.assertTrue(result['complete'])
    def test_previously_tail_only_cache_is_not_full_history(self):
        ps.atomic_write(self.root/ps.LEDGER_CACHE, {'schema':ps.LEDGER_SCHEMA,'url':'https://market.invalid/api/ledger',
            'cursor':5,'head_hash':'5','rows':self.rows[-2:],'gaps':[],'link_breaks':[],'conflicts':[]})
        result = ps.collect_ledger(self.root, self.fetch, 'https://market.invalid/api/ledger')
        self.assertEqual(self.calls[0], 0)
        self.assertEqual([r['seq'] for r in result['rows']], list(range(1,6)))
if __name__ == '__main__': unittest.main()
