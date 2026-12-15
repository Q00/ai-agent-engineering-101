"""r7 (owner chat "비식품만 사"): staged decision_transport_launch only offers kind 'goods' candidates."""
import importlib.util, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
sys.path[:0] = [str(D)]
sys.path.append(str(HERE.parents[2].parents[2] / 'scripts' / 'round4'))
spec = importlib.util.spec_from_file_location('dtl_r7', HERE / 'staged' / 'decision_transport_launch.py')
t = importlib.util.module_from_spec(spec); spec.loader.exec_module(t)

CAT = [{'sku': 'Gf', 'name': '크리넥스 맛 칼국수', 'kind': 'food'},
       {'sku': 'Gg', 'name': '크리넥스 3겹 24롤', 'kind': 'goods'},
       {'sku': 'Gx', 'name': '크리넥스 이상한', 'kind': None}, 'junk']


class GoodsOnly(unittest.TestCase):
    def test_filter(self):
        self.assertEqual([c['sku'] for c in t.owner_buyable(CAT)], ['Gg'])

    def test_search_never_returns_food(self):
        found, rej = t.search_catalog(t.owner_buyable(CAT), [{'post_id': '1', 'terms': ['크리넥스']}])
        self.assertEqual([c['sku'] for q in found for c in q['candidates']], ['Gg'])
        found, rej = t.search_catalog(t.owner_buyable(CAT), [{'post_id': '1', 'terms': ['칼국수']}])
        self.assertEqual((found, rej[0]['error']), ([], 'no_match'))

    def test_decide_uses_filter_and_prompt_states_policy(self):
        src = (HERE / 'staged' / 'decision_transport_launch.py').read_text(encoding='utf-8')
        self.assertIn('search_catalog(owner_buyable(catalog), queries or [])', src)
        self.assertEqual(src.count('search_catalog(catalog, queries or'), 0)
        import types
        kit = types.SimpleNamespace()
        t._system = lambda k: 'sys'
        m = t.build_query_messages(kit, {'demand_source_sha256': 'x'}, [{'id': 1, 'text': 'a'}], 'od-1')
        self.assertIn('OWNER POLICY: we buy ONLY non-perishable goods', m[1]['content'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
