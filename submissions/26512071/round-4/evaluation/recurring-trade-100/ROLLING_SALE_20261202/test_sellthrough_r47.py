"""r47 offline tests: staged market_sellthrough / owner_batch / decision_transport_launch / PARENT_NEXT_WINDOW_RUN.
No network, no live state: modules are exec'd from staged/ with __file__ set to their live path; the state file is a temp."""
import hashlib, importlib.util, json, re, sys, tempfile, types, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE / 'staged'
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'


def load(name, live):
    spec = importlib.util.spec_from_file_location(name, str(S / (live.name)))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    src = (S / live.name).read_bytes()
    exec(compile(src, str(live), 'exec'), m.__dict__.update(__file__=str(live), __name__=name) or m.__dict__)
    return m


sys.path.insert(0, str(D))
ms = load('market_sellthrough', D / 'market_sellthrough.py')
ob = load('owner_batch', D / 'owner_batch.py')
dt = load('decision_transport_launch', D / 'decision_transport_launch.py')
CAT = [{'sku': 'GRICE', 'name': '쌀 5kg', 'kind': 'food', 'shelf_hours': 720},
       {'sku': 'GTEA', 'name': '둥굴레차', 'kind': 'food', 'shelf_hours': 720},
       {'sku': 'GEGG', 'name': '계란', 'kind': 'food', 'shelf_hours': 96},
       {'sku': 'GLOSS', 'name': '손해품', 'kind': 'goods', 'shelf_hours': None}]
NOW = 1_800_000_000.0


def rows(start, n_rice=12, n_tea=3, n_loss=12, n_egg=20):
    out, seq = [], start

    def add(kind, data, ts=NOW - 100):
        nonlocal seq
        seq += 1
        out.append({'seq': seq, 'ts': ts, 'kind': kind, 'data': data})
    for _ in range(n_rice):
        add('settle', {'sku': 'GRICE', 'amount': 14700})
    add('supply', {'sku': 'GRICE', 'qty': 10, 'total': 108790})
    for _ in range(n_tea):
        add('settle', {'sku': 'GTEA', 'amount': 2741})
    add('supply', {'sku': 'GTEA', 'qty': 5, 'total': 11515})
    for _ in range(n_loss):
        add('settle', {'sku': 'GLOSS', 'amount': 1000})
    add('supply', {'sku': 'GLOSS', 'qty': 1, 'total': 1500})
    for _ in range(n_egg):
        add('settle', {'sku': 'GEGG', 'amount': 8144})
    add('supply', {'sku': 'GEGG', 'qty': 1, 'total': 6474})
    add('settle', {'sku': 'GRICE', 'amount': 99999}, ts=NOW - 90000)   # older than 24 h -> pruned
    add('join', {'name': 'x'})
    return out


class SellThrough(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()) / 'state.json'

    def test_post_lists_only_buyable_profitable_frequent(self):
        r = rows(0)
        p = ms.window_post(dt.owner_buyable(CAT), now=NOW, path=self.tmp, get=lambda after: [x for x in r if x['seq'] > after])
        self.assertIsNotNone(p)
        self.assertLess(p['id'], 0)
        self.assertEqual(p['role'], 'buyer')
        self.assertEqual([x['sku'] for x in p['items']], ['GRICE'])        # tea < MIN_SOLD, loss <= cost, egg not buyable
        self.assertEqual(p['items'][0]['median_sale'], 14700)
        self.assertEqual(p['items'][0]['median_wholesale_unit'], 10879)
        self.assertIn('손님 글 아님', p['text'])
        self.assertIn('market_sellthrough', p['text'])

    def test_incremental_cursor_and_prune(self):
        r = rows(0)
        calls = []
        g = lambda after: calls.append(after) or [x for x in r if x['seq'] > after]
        ms.window_post(CAT, now=NOW, path=self.tmp, get=g)
        s = ms.load(self.tmp)
        self.assertEqual(s['cursor'], r[-1]['seq'])
        self.assertFalse(any(x[2] == 99999 for x in s['settles']))
        ms.window_post(CAT, now=NOW, path=self.tmp, get=g)
        self.assertEqual(calls[-1], r[-1]['seq'])

    def test_network_error_keeps_state_and_goes_stale(self):
        r = rows(0)
        ms.window_post(CAT, now=NOW, path=self.tmp, get=lambda after: [x for x in r if x['seq'] > after])

        def boom(after):
            raise OSError('down')
        self.assertIsNotNone(ms.window_post(CAT, now=NOW + 60, path=self.tmp, get=boom))       # last good state still fresh
        self.assertIsNone(ms.window_post(CAT, now=NOW + ms.STALE_S + 120, path=self.tmp, get=boom))  # stale -> no post
        self.assertIn('OSError', ms.load(self.tmp).get('last_error', ''))

    def test_bad_rows_do_not_raise(self):
        self.assertIsNone(ms.window_post(CAT, now=NOW, path=self.tmp, get=lambda after: [{'seq': 'x'}]))


class Kinds(unittest.TestCase):
    def dec(self, kind):
        return {'schema': ob.DECISION_SCHEMA, 'lease_id': 'l', 'server_nonce': 'n', 'catalog_snapshot_sha256': 'c',
                'demand_source_sha256': 'd', 'demand_source_id': '-29950000', 'demand_kind': kind, 'sku': 'GRICE',
                'customer_explicit_qty': None, 'customer_conditions': {'grade': None, 'max_credits': None, 'min_life_s': None},
                'proposed_purchase_qty': 1, 'proposed_purchase_qty_label': ob.QTY_LABEL, 'resale_credits': 14000,
                'rationale': 'r'}

    def test_market_sellthrough_ok_refused_kinds_still_refused(self):
        self.assertIsNone(ob.decision_problem(self.dec('market_sellthrough')))
        self.assertIsNone(ob.decision_problem(self.dec('customer_request')))
        for k in ('past_settlement', 'purchase_refusal', 'seller_ad', 'other'):
            self.assertEqual(ob.decision_problem(self.dec(k)), 'not_customer_demand')

    def test_owner_batch_only_kind_line_changed(self):
        live = (D / 'owner_batch.py').read_text(encoding='utf-8').splitlines()
        new = (S / 'owner_batch.py').read_text(encoding='utf-8').splitlines()
        import difflib
        diff = [l for l in difflib.unified_diff(live, new, lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---')]
        self.assertEqual(len([l for l in diff if l.startswith('-')]), 1)
        self.assertTrue(all('DEMAND_KINDS_OK' in l or l.startswith('+#') for l in diff), diff)


class Prompts(unittest.TestCase):
    kit = types.SimpleNamespace(WORLD='w', FORMAT='f')
    snap = {'demand_source_sha256': 'd', 'lease_id': 'l', 'catalog_snapshot_sha256': 'c'}

    def test_stage1_note_and_skeleton(self):
        m = dt.build_query_messages(self.kit, self.snap, [{'id': -1, 'text': 't'}], 'n')
        self.assertIn('NEGATIVE id is NOT a customer', m[1]['content'])
        sk = dt.decision_skeleton(self.snap, 'n')
        self.assertEqual(sk['demand_kind'], '<customer_request | market_sellthrough>')
        m2 = dt.build_messages(self.kit, self.snap, [{'id': -1, 'text': 't'}], 'n',
                               [{'post_id': '-1', 'terms': ['쌀'], 'candidates': CAT[:1]}], '{}')
        self.assertIn('exactly when demand_source_id is', m2[1]['content'])
        self.assertIn('"id": -1', m2[1]['content'])

    def test_owner_buy_policy_unchanged(self):
        self.assertEqual(dt.OWNER_BUY_KINDS, frozenset({'goods'}))
        self.assertEqual(dt.OWNER_FOOD_MIN_SHELF_HOURS, 720)


class Runner(unittest.TestCase):
    src = (S / 'PARENT_NEXT_WINDOW_RUN.py').read_text(encoding='utf-8')

    def test_pin_matches_staged_module(self):
        pin = re.search(r"SELLTHROUGH_SHA='([0-9a-f]{64})'", self.src).group(1)
        self.assertEqual(pin, hashlib.sha256((S / 'market_sellthrough.py').read_bytes()).hexdigest())

    def test_mismatch_rule(self):
        rule = lambda d: (d.get('demand_kind') == 'market_sellthrough') != str(d.get('demand_source_id')).startswith('-')
        self.assertFalse(rule({'demand_kind': 'market_sellthrough', 'demand_source_id': '-29950000'}))
        self.assertFalse(rule({'demand_kind': 'customer_request', 'demand_source_id': '78172'}))
        self.assertTrue(rule({'demand_kind': 'market_sellthrough', 'demand_source_id': '78172'}))
        self.assertTrue(rule({'demand_kind': 'customer_request', 'demand_source_id': '-29950000'}))
        self.assertIn("if(d.get('demand_kind')=='market_sellthrough')!=str(d.get('demand_source_id')).startswith('-')", self.src)

    def test_order_summary_after_r40_filter_and_before_snapshot_write(self):
        i40 = self.src.index("catalog=[x for x in catalog if x['sku']not in r40_dropped]")
        ist = self.src.index('st_post=sellthrough_post(transport.owner_buyable(catalog))')
        idp = self.src.index("dp.write_text(")
        self.assertLess(i40, ist)
        self.assertLess(ist, idp)
        self.assertIn("if x['id']>0]", self.src)

    def test_runner_compiles(self):
        compile(self.src, 'PARENT_NEXT_WINDOW_RUN.py', 'exec')


if __name__ == '__main__':
    unittest.main(verbosity=1)
