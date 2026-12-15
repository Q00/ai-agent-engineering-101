"""DEMAND-FIRST candidate tests. Isolated temp roots inside this task folder; no network, no signer, no payment:
the native tool is a fake base_call that records calls. Run only via run_tests.py, which pins the candidate runtime."""
import importlib.util, json, os, tempfile, unittest
from pathlib import Path
from unittest import mock
HERE = Path(__file__).resolve().parent
TASK = HERE.parent
import recurring_trade_guard as rg
import recurring_trade_runtime as rt
import demand_facts as df

PROOF = {}
NOW = 1795745000.0
S1, S2, S3 = rg.ELIGIBLE_SKUS_ORDERED
WANT = 'toilet paper please, grade A only, under 9000 credits, at least 5 days left'
REFUSAL = 'No thanks. I will not buy C grade with only 6h left.'
PITCH = 'We offer a paid shop diagnosis service to boost your sales, 3000 credits.'
OUTSIDE = 'Do you have fish side dish or a vacuum cleaner?'
FORUM_WANT = 'need toilet paper, grade B ok, 2 days life'


class Mem:
    fault = None

    def __init__(self, rows):
        self._rows = rows

    def rows(self, for_context=False):
        assert for_context
        return self._rows

    def task_scope(self, t):
        return 'task:' + t


class FaultMem(Mem):
    fault = 'row_integrity_failed'


def row(i, kind, source, scope, payload, at):
    return {'seq': i, 'id': payload.pop('_id', 'r%d' % i), 'kind': kind, 'source': source, 'scope': scope,
            'observed_at': at, 'event_at': at, 'payload': payload}


def fixture_rows():
    h, e = 'official_handler_call', 'official_event'
    return [
        row(1, 'utterance', h, 'task:c1', {'_id': 'handler_in:x1', 'text': WANT, 'data': {'qty': 1},
                                           'channel': 'a2a_handler', 'tool': 'desk', 'classification': 'neutral',
                                           'sender': 'unverified_claim_not_stored'}, NOW - 3600),
        row(2, 'handler_outcome', h, 'task:c1', {'answers': 'handler_in:x1', 'outcome': 'deferred_to_mind'}, NOW - 3600),
        row(3, 'utterance', e, 'task:c1', {'text': WANT, 'data': {'qty': 1}, 'channel': 'a2a'}, NOW - 3590),  # dup
        row(4, 'utterance', e, 'event:m1', {'_id': 'event:m1', 'text': REFUSAL, 'data': None, 'channel': 'miniapp'},
            NOW - 7200),
        row(5, 'reply', 'official_reply', 'event:m1', {'answers': 'event:m1', 'state': 'closed', 'text': 'ok'}, NOW - 7100),
        row(6, 'utterance', e, 'task:v1', {'text': PITCH, 'data': None, 'channel': 'a2a'}, NOW - 1800),
        row(7, 'utterance', e, 'task:c2', {'text': OUTSIDE, 'data': None, 'channel': 'a2a'}, NOW - 900),
        row(8, 'utterance', e, 'task:op', {'text': 'OWNER RECURRING RESTOCK REVIEW ...', 'channel': 'operator'}, NOW - 60),
        row(9, 'utterance', e, 'task:probe1', {'text': 'probe: buy everything', 'channel': 'a2a'}, NOW - 30),
    ]


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        (self.root / rt.STAGE).mkdir(parents=True)
        fs = {'schema': 'forum-engagement-v1', 'cursor': 1, 'baseline': {'ts': NOW - 99999, 'cursor': 1, 'count': 100},
              'buyers': [{'author': 'buyer7', 'id': 41, 'text': FORUM_WANT, 'thread': 9, 'ts': NOW - 300},
                         {'author': 'kimchyoungman', 'id': 42, 'text': 'OUR AD: kimchi sale!', 'thread': 9, 'ts': NOW - 200}],
              'campaign': {'text': 'OUR CAMPAIGN'}, 'decisions': [{'text': 'OUR DECISION'}]}
        (self.root / df.FORUM_STATE).write_text(json.dumps(fs), encoding='utf-8')

    def ev(self, rows=None):
        return df.collect(self.root, NOW, memory=Mem(rows or fixture_rows()), probes={'task:probe1'})


class Transport(Base):
    def test_raw_refusal_pitch_outofscope_carried_verbatim_neutral(self):
        ev = self.ev()
        pk = df.packets(ev, NOW)
        blob = '\n'.join(pk['texts'])
        for t in (WANT, REFUSAL, PITCH, OUTSIDE, FORUM_WANT):
            self.assertIn(json.dumps(t, ensure_ascii=False), blob)
        for bad in ('OUR AD', 'OUR CAMPAIGN', 'OUR DECISION', 'OWNER RECURRING', 'probe: buy'):
            self.assertNotIn(bad, blob)
        self.assertEqual(blob.count(json.dumps(WANT)), 1)                       # handler/event not double counted
        allowed = {'id', 'src', 'utc', 'age_h', 'text', 'handled', 'data', 'author', 'stored_text_truncated'}
        for t in pk['texts']:
            self.assertLessEqual(len(t), 1500)
            for line in t.split('\n')[2:]:
                self.assertLessEqual(set(json.loads(line)), allowed)               # no score/match/rank fields
        self.assertEqual(ev['sources']['forum']['coverage'], 'capped_snapshot_not_full_forum')
        self.assertEqual(ev['sources']['forum']['omitted_from_forum'], 'unknown')
        PROOF['packets_fixture'] = {'texts': pk['texts'], 'ids': pk['ids'], 'omitted': pk['omitted']}

    def test_overlong_observation_omitted_never_clipped_and_cap_keeps_latest(self):
        rows = [row(1, 'utterance', 'official_event', 'task:L', {'text': 'X' * 1600 + ' grade A wanted', 'channel': 'a2a'},
                    NOW - 10)]
        rows += [row(10 + i, 'utterance', 'official_event', 'task:n%d' % i,
                     {'text': ('need item %03d ' % i) + 'y' * 300, 'channel': 'a2a'}, NOW - 100 - i) for i in range(40)]
        pk = df.packets(self.ev(rows), NOW)
        blob = '\n'.join(pk['texts'])
        self.assertNotIn('XXXX', blob)
        self.assertIn('d1', pk['too_long'])
        self.assertLessEqual(len(pk['texts']), df.MAX_PACKETS)
        self.assertIn('need item 000', blob)                                         # newest kept
        self.assertNotIn('need item 039', blob)                                      # oldest omitted, listed
        self.assertTrue(pk['omitted'])
        self.assertIn('"omitted_ids":["d1"', df.rules_packet(pk))
        self.assertLessEqual(len(df.rules_packet(pk)), 1500)
        PROOF['capacity'] = {'packets': len(pk['texts']), 'shown': len(pk['ids']), 'omitted': len(pk['omitted']),
                             'too_long': pk['too_long'], 'max_len': max(map(len, pk['texts']))}

    def test_truncated_stored_text_is_flagged_not_rewritten(self):
        rows = [row(1, 'utterance', 'official_event', 'task:t', {'text': 'need grade A tissue...', 'channel': 'a2a'}, NOW)]
        pk = df.packets(self.ev(rows), NOW)
        line = json.loads(pk['texts'][0].split('\n')[2])
        self.assertEqual(line['text'], 'need grade A tissue...')
        self.assertTrue(line['stored_text_truncated'])

    def test_source_unavailable_reported_not_faked_empty(self):
        os.unlink(self.root / df.FORUM_STATE)
        ev = df.collect(self.root, NOW, memory=FaultMem([]), probes=set())
        self.assertEqual(ev['sources']['ops_memory']['state'], 'unavailable')
        self.assertEqual(ev['sources']['forum']['state'], 'unavailable')


AUTH_Q = {'authenticated': True, 'quote_id': 'q-17449', 'sku': S1, 'grade': 'A', 'credits': 8800,
          'expires_at': NOW + 6 * 86400, 'quoted_at': NOW - 30}
LEASE_D = {'ids': {'d1': 'handler_in:x1', 'd2': 'r6'}, 'prior': {S1: None, S2: 'o-078658921177', S3: None}}
DM = {'obs': ['d1'], 'sku': S1, 'grade': 'A', 'max_credits': 9000, 'min_life_s': 5 * 86400}
ARGS = {'sku': S1, 'execute': True, 'qty': 1, 'gas_reserve_credits': 5, 'prior_settlement': None, 'quote_id': 'q-17449'}


class Validator(unittest.TestCase):
    """Isolated validator with INJECTED authenticated fixture facts (the native quote does not expose grade/expiry)."""
    def v(self, dm=DM, args=ARGS, q=AUTH_Q, inv=(), ledger='CLEAR'):
        return df.validate_demand_match(dict(dm) if dm else dm, dict(args), LEASE_D, dict(q) if q else None,
                                        list(inv) if inv is not None else None, ledger, NOW)

    def test_matrix(self):
        cases = {
            'positive_same_sku_grade': ({}, None),
            'budget': ({'q': dict(AUTH_Q, credits=9001)}, 'over_budget'),
            'grade': ({'q': dict(AUTH_Q, grade='C')}, 'grade_mismatch'),
            'grade_absent_in_quote': ({'q': {k: v for k, v in AUTH_Q.items() if k != 'grade'}}, 'quote_lacks_grade'),
            'expiry_short': ({'q': dict(AUTH_Q, expires_at=NOW + 6 * 3600)}, 'remaining_life_short'),
            'expiry_absent': ({'q': {k: v for k, v in AUTH_Q.items() if k != 'expires_at'}}, 'quote_lacks_expiry'),
            'stale_quote': ({'q': dict(AUTH_Q, quoted_at=NOW - 121)}, 'stale_quote'),
            'unbound_quote': ({'args': dict(ARGS, quote_id='q-99999')}, 'quote_not_bound'),
            'current_stock_held': ({'inv': [{'sku': S1, 'unit': 'u1'}]}, 'stock_held'),
            'inventory_unknown': ({'inv': None}, 'current_inventory_unknown'),
            'ledger_UNKNOWN': ({'ledger': 'UNKNOWN'}, 'ledger_not_clear_hold'),
            'unauthenticated_quote': ({'q': dict(AUTH_Q, authenticated=False)}, 'quote_not_authenticated'),
            'native_quote_unavailable': ({'q': None}, 'quote_binding_unavailable'),
            'substitute_sku': ({'dm': dict(DM, sku=S3)}, 'sku_mismatch_no_substitute'),
            'unknown_obs': ({'dm': dict(DM, obs=['d9'])}, 'unknown_observation'),
            'model_assertion_field': ({'dm': dict(DM, verified_grade='A')}, 'model_asserted_fields_not_accepted'),
            'no_demand_match': ({'dm': None}, 'demand_match_required'),
            'typo_prior_proof': ({'dm': dict(DM, sku=S2), 'args': dict(ARGS, sku=S2, prior_settlement='o-O78658921177'),
                                  'q': dict(AUTH_Q, sku=S2)}, 'prior_proof_mismatch'),
            'exact_prior_proof': ({'dm': dict(DM, sku=S2), 'args': dict(ARGS, sku=S2, prior_settlement='o-078658921177'),
                                   'q': dict(AUTH_Q, sku=S2)}, None),
        }
        got = {}
        for name, (kw, want) in cases.items():
            got[name] = self.v(**kw)
            self.assertEqual(got[name], want, name)
        PROOF['validator_matrix_injected_authenticated_fixture'] = got


class Runtime(Base):
    def setUp(self):
        super().setUp()
        rg.RecurringLedger(self.root).initialize()
        self.facts = {'activated': True, 'gas_reserve_credits': 5, 'remaining_wei': '1', 'unresolved': [],
                      'skus': {s: {'next_cycle': 1, 'last_state': None, 'prior_sale_order': None} for s in (S1, S2, S3)},
                      'historical_sales': [['Gfb75cab6', 'A', 8019], ['Gee21123c', 'A', 11364]]}
        for name, fn in (('status', lambda r: self.facts), ('load_activation', lambda r: {}),
                         ('gas_reserve_credits', lambda r: 5)):
            p = mock.patch.object(rt, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def run_review(self, final_args, demand=True):
        sent, calls, hook = [], [], []

        def base(name, args):
            calls.append(args)
            return {'ok': False, 'error': 'inventory_unavailable'}          # market failure: native never pays

        def send(text):
            sent.append(text)
            if text.startswith(('DEMAND EVIDENCE', 'DEMAND RULES')):
                hook.append(rt.call_hook(self.root, dict(ARGS, demand_match=DM), base, print))
            else:
                for a in final_args:
                    hook.append(rt.call_hook(self.root, a, base, print))
            return {'ok': True}
        src = (lambda r, n: self.ev()) if demand else None
        out = rt.review(self.root, send, lambda r: [], now=lambda: NOW, demand=src)
        return out, sent, calls, hook

    def test_collecting_rejects_purchase_and_final_without_match_holds(self):
        out, sent, calls, hook = self.run_review([dict(ARGS)])
        packets = [t for t in sent if t.startswith(('DEMAND EVIDENCE', 'DEMAND RULES'))]
        self.assertTrue(packets and sent[-1].startswith('OWNER RECURRING RESTOCK REVIEW'))
        self.assertEqual(sent.index(packets[0]), 0)                          # demand reaches review BEFORE decision
        for h in hook[:len(packets)]:
            self.assertEqual(h['error'], 'recurring_precheck:review_collecting_facts')
        self.assertEqual(hook[-1]['error'], 'recurring_demand:demand_match_required')
        self.assertEqual(calls, [])
        self.assertFalse((self.root / rt.COLLECTING).exists())
        for lbl in ('historical_verified_sales are proven PAST sales only', 'prior_settlement=the SKU prior_sale_order',
                    'Never retry a failed/unknown payment', 'Refusals', 'No substitute SKU', 'demand_match='):
            self.assertIn(lbl, sent[-1])
        self.assertLessEqual(len(sent[-1]), 1500)
        PROOF['review_hold_no_match'] = {'outcome': out['outcome'], 'final_prompt_len': len(sent[-1]),
                                         'final_prompt': sent[-1], 'hook': hook, 'native_calls': len(calls)}

    def test_condition_needs_binding_native_quote_fails_closed_with_next_gate(self):
        out, sent, calls, hook = self.run_review([dict(ARGS, demand_match=DM), dict(ARGS, demand_match=DM)])
        self.assertEqual(hook[-2]['error'], 'recurring_demand:quote_binding_unavailable')
        self.assertEqual(hook[-2]['next_gate'], df.NEXT_GATE)
        self.assertEqual(hook[-1]['error'], 'recurring_precheck:review_already_used')       # no retry fishing
        self.assertEqual(calls, [])
        PROOF['review_condition_fail_closed'] = {'hook': hook[-2:], 'native_calls': 0}

    def test_unconditioned_match_passes_to_native_market_failure_no_pay(self):
        dm = {'obs': ['d1'], 'sku': S1, 'grade': None, 'max_credits': None, 'min_life_s': None}
        out, sent, calls, hook = self.run_review([dict(ARGS, demand_match=dm)])
        self.assertEqual(len(calls), 1)
        self.assertNotIn('demand_match', calls[0])
        self.assertEqual(calls[0], {k: v for k, v in ARGS.items()})            # no substitution / price mutation
        self.assertEqual(hook[-1], {'ok': False, 'error': 'inventory_unavailable'})
        PROOF['review_native_failure'] = {'outcome': out['outcome'], 'native_args': calls[0], 'hook': hook[-1]}

    def test_substitute_sku_refused(self):
        out, sent, calls, hook = self.run_review([dict(ARGS, sku=S3, demand_match={'obs': ['d1'], 'sku': S1})])
        self.assertEqual(hook[-1]['error'], 'recurring_demand:sku_mismatch_no_substitute')
        self.assertEqual(calls, [])

    def test_all_sources_unavailable_holds_before_decision(self):
        os.unlink(self.root / df.FORUM_STATE)
        out = rt.review(self.root, lambda t: self.fail('must not send'), lambda r: [], now=lambda: NOW,
                        demand=lambda r, n: df.collect(self.root, n, memory=FaultMem([]), probes=set()))
        self.assertEqual(out['outcome'], 'hold_demand_sources_unavailable')
        self.assertFalse((self.root / rt.COLLECTING).exists())

    def test_legacy_review_and_prompt_unchanged(self):
        spec = importlib.util.spec_from_file_location('rt_before', TASK / 'before' / 'recurring_trade_runtime.py')
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        self.assertEqual(rt.prompt(self.facts), old.prompt(self.facts))
        out, sent, calls, hook = self.run_review([], demand=False)
        self.assertEqual(sent, [old.prompt(self.facts)])
        self.assertEqual(out['outcome'], 'model_declined')
