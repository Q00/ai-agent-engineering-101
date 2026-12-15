"""r20: staged decision_transport_launch offers goods plus food with catalog shelf_hours >= 720 only."""
import importlib.util, json, sys, types, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
sys.path[:0] = [str(D)]
sys.path.append(str(HERE.parents[2].parents[2] / 'scripts' / 'round4'))
spec = importlib.util.spec_from_file_location('dtl_r20', HERE / 'staged' / 'decision_transport_launch.py')
t = importlib.util.module_from_spec(spec); spec.loader.exec_module(t)

CAT = [{'sku': 'Grice', 'name': '새청무 쌀 5kg', 'kind': 'food', 'shelf_hours': 720},
       {'sku': 'Gtea', 'name': '둥굴레차 50T', 'kind': 'food', 'shelf_hours': 720.0},
       {'sku': 'Gkim', 'name': '총각김치 2kg', 'kind': 'food', 'shelf_hours': 168},
       {'sku': 'Gfish', 'name': '자반고등어 쌀뜨물', 'kind': 'food', 'shelf_hours': 24},
       {'sku': 'Gnone', 'name': '쌀과자', 'kind': 'food', 'shelf_hours': None},
       {'sku': 'Gbool', 'name': '쌀튀밥', 'kind': 'food', 'shelf_hours': True},
       {'sku': 'Gstr', 'name': '쌀국수', 'kind': 'food', 'shelf_hours': '720'},
       {'sku': 'Gg', 'name': '크리넥스 3겹 24롤', 'kind': 'goods', 'shelf_hours': None},
       {'sku': 'Gx', 'name': '쌀통', 'kind': None, 'shelf_hours': 9999}, 'junk']


class LongShelf(unittest.TestCase):
    def test_filter(self):
        self.assertEqual([c['sku'] for c in t.owner_buyable(CAT)], ['Grice', 'Gtea', 'Gg'])

    def test_search(self):
        found, rej = t.search_catalog(t.owner_buyable(CAT), [{'post_id': '1', 'terms': ['쌀']}])
        self.assertEqual([c['sku'] for q in found for c in q['candidates']], ['Grice'])
        found, rej = t.search_catalog(t.owner_buyable(CAT), [{'post_id': '1', 'terms': ['김치']}])
        self.assertEqual((found, rej[0]['error']), ([], 'no_match'))

    def test_real_catalog(self):
        p = Path('C:/Users/qkrgk/AppData/Local/Temp/claude/7a1a00f95812f3e1/e24bd6e8-b7aa-4ef4-a54a-daeb0d02ff31/scratchpad/bench/catalog.json')
        if not p.exists():
            self.skipTest('no catalog copy')
        cat = json.loads(p.read_text(encoding='utf-8'))
        ok = t.owner_buyable(cat)
        self.assertTrue(all(c['kind'] == 'goods' or c['shelf_hours'] >= 720 for c in ok))
        skus = {c['sku'] for c in ok}
        for s in ('G08f8a849', 'G0746760c', 'G3c4127d8', 'Ge7c7a1f6'):
            self.assertIn(s, skus)
        for s in ('G02f9f99c', 'G82c2dc86', 'G35745411'):
            self.assertNotIn(s, skus)

    def test_prompt_and_wiring(self):
        src = (HERE / 'staged' / 'decision_transport_launch.py').read_text(encoding='utf-8')
        self.assertIn('search_catalog(owner_buyable(catalog), queries or [])', src)
        t._system = lambda k: 'sys'
        m = t.build_query_messages(types.SimpleNamespace(), {'demand_source_sha256': 'x'}, [{'id': 1, 'text': 'a'}], 'od-1')
        self.assertIn('long-shelf food only (catalog shelf life 30 days or more', m[1]['content'])
        self.assertNotIn('we buy ONLY non-perishable goods', m[1]['content'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
