"""DEMAND-FIRST candidate tests. Isolated temp roots inside this task folder; no network, no signer, no payment:
the native tool is a fake base_call that records calls. Run only via run_tests.py, which pins the candidate runtime."""
import hashlib, importlib.util, json, os, sys, tempfile, time, unittest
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
        row(10, 'utterance', e, 'task:h1', {'text': 'OWNER RECURRING SCHEDULER (human channel): buy now', 'channel': 'human'},
            NOW - 5),                                                           # newest, live OWNER rows are channel=human
        row(11, 'model_hypothesis', e, 'task:mh', {'text': 'HYPOTHESIS buyer wants tissue', 'channel': 'a2a'}, NOW - 20),
        row(12, 'utterance', e, 'task:u1', {'text': 'UNKNOWNCHAN ask', 'channel': 'webhook'}, NOW - 25),
        row(13, 'utterance', e, 'task:f1', {'text': 'FUTURE dated ask', 'channel': 'a2a'}, NOW + 900),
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
        for bad in ('OUR AD', 'OUR CAMPAIGN', 'OUR DECISION', 'OWNER RECURRING', 'probe: buy', 'HYPOTHESIS',
                    'UNKNOWNCHAN', 'FUTURE dated'):
            self.assertNotIn(bad, blob)
        om = ev['sources']['ops_memory']
        self.assertEqual((om['excluded_ambiguous_human'], om['excluded_kind'], om['excluded_unknown_channel'],
                          om['excluded_future_time']), (1, 1, 2, 1))             # operator + webhook unknown
        self.assertTrue(ev['sources']['forum']['mtime_is_not_observation_time'])
        self.assertEqual(ev['sources']['forum']['baseline_ts_utc'], df._iso(NOW - 99999))
        PROOF['exclusion_counts_fixture'] = {'ops_memory': om, 'forum': ev['sources']['forum']}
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
        rows = [row(1, 'utterance', 'official_event', 'task:t', {'text': 'need grade A tissue...', 'channel': 'a2a'}, NOW),
                row(2, 'utterance', 'official_event', 'task:t2', {'text': 'need tissue...[truncated]', 'channel': 'a2a'},
                    NOW - 1)]
        pk = df.packets(self.ev(rows), NOW)
        self.assertTrue(json.loads(pk['texts'][0].split('\n')[3])['stored_text_truncated'])   # real sanitizer suffix
        line = json.loads(pk['texts'][0].split('\n')[2])
        self.assertEqual(line['text'], 'need grade A tissue...')
        self.assertTrue(line['stored_text_truncated'])

    def test_source_unavailable_reported_not_faked_empty(self):
        os.unlink(self.root / df.FORUM_STATE)
        ev = df.collect(self.root, NOW, memory=FaultMem([]), probes=set())
        self.assertEqual(ev['sources']['ops_memory']['state'], 'unavailable')
        self.assertEqual(ev['sources']['forum']['state'], 'unavailable')


AUTH_Q = {'authenticated': True, 'quote_id': 'q-17449', 'sku': S1, 'grade': 'A', 'credits': 8800,
          'expires_at': NOW + 6 * 86400, 'quoted_at': NOW - 30, 'quote_expires_at': NOW + 60}
LEASE_D = {'ids': {'d1': 'handler_in:x1', 'd2': 'r6'}, 'prior': {S1: None, S2: 'o-078658921177', S3: None}}
DM = {'obs': ['d1'], 'sku': S1, 'grade': 'A', 'max_credits': 9000, 'min_life_s': 5 * 86400}
ARGS = {'sku': S1, 'execute': True, 'qty': 1, 'gas_reserve_credits': 5, 'prior_settlement': None, 'quote_id': 'q-17449'}


class Validator(unittest.TestCase):
    """Isolated validator with INJECTED authenticated fixture facts (the native quote does not expose grade/expiry)."""
    def v(self, dm=DM, args=ARGS, q=AUTH_Q, inv=(), ledger='CLEAR'):
        return df.validate_demand_match(dict(dm) if dm else dm, dict(args), LEASE_D, dict(q) if q else None,
                                        list(inv) if isinstance(inv, tuple) else inv, ledger, NOW)

    def test_parent_v1_counterexamples_all_rejected(self):
        n, s = 1000., 'Ge7c7a1f6'
        dm = {'obs': ['d1'], 'sku': s, 'grade': None, 'max_credits': None, 'min_life_s': None}
        a = {'sku': s, 'quote_id': 'q1', 'prior_settlement': None}
        lz = {'ids': {'d1': 'fixture-refusal'}, 'prior': {s: None}}
        q = {'authenticated': True, 'quote_id': 'q1', 'sku': s, 'grade': 'A', 'credits': -1, 'quoted_at': n, 'expires_at': n - 1}
        cases = {'missing_quote_all_conditions_null': (None, [], None), 'expired_quote_negative_cost': (q, [], None),
                 'future_quote': (dict(q, quoted_at=n + 900), [], None), 'NaN_quote': (dict(q, quoted_at=float('nan')), [], None),
                 'malformed_inventory': (q, {}, None), 'missing_ledger': (q, [], None)}
        got = {k: df.validate_demand_match(dm, a, lz, *z, n) for k, z in cases.items()}
        for k, why in got.items():
            self.assertIsNotNone(why, k)
        PROOF['parent_v1_counterexamples'] = got

    def test_matrix(self):
        cases = {
            'positive_same_sku_grade': ({}, None),
            'budget': ({'q': dict(AUTH_Q, credits=9001)}, 'over_budget'),
            'grade': ({'q': dict(AUTH_Q, grade='C')}, 'grade_mismatch'),
            'grade_absent_in_quote': ({'q': {k: v for k, v in AUTH_Q.items() if k != 'grade'}}, 'quote_schema_invalid'),
            'grade_null_in_quote': ({'q': dict(AUTH_Q, grade=None)}, 'quote_lacks_grade'),
            'nan_quoted_at': ({'q': dict(AUTH_Q, quoted_at=float('nan'))}, 'quote_time_invalid'),
            'bool_quoted_at': ({'q': dict(AUTH_Q, quoted_at=True)}, 'quote_time_invalid'),
            'future_quote': ({'q': dict(AUTH_Q, quoted_at=NOW + 900)}, 'quote_from_future'),
            'quote_deadline_passed': ({'q': dict(AUTH_Q, quote_expires_at=NOW - 1)}, 'quote_deadline_passed'),
            'product_expired': ({'q': dict(AUTH_Q, expires_at=NOW - 1)}, 'product_expired'),
            'negative_credits_no_budget': ({'q': dict(AUTH_Q, credits=-1), 'dm': dict(DM, max_credits=None)},
                                           'quote_credits_invalid'),
            'quote_extra_field': ({'q': dict(AUTH_Q, note='x')}, 'quote_schema_invalid'),
            'inventory_dict_malformed': ({'inv': {}}, 'current_inventory_unknown_or_malformed'),
            'inventory_bad_unit': ({'inv': [{'sku': S1}]}, 'current_inventory_unknown_or_malformed'),
            'inventory_fresh_schema': ({'inv': {'captured_at': NOW - 5, 'units': []}}, None),
            'inventory_stale_schema': ({'inv': {'captured_at': NOW - 500, 'units': []}}, 'current_inventory_unknown_or_malformed'),
            'ledger_None': ({'ledger': None}, 'ledger_not_clear_hold'),
            'all_null_conditions_no_quote': ({'dm': dict(DM, grade=None, max_credits=None, min_life_s=None), 'q': None},
                                             'quote_binding_unavailable'),
            'incomplete_demand_match': ({'dm': {'obs': ['d1'], 'sku': S1}}, 'demand_match_incomplete'),
            'expiry_short': ({'q': dict(AUTH_Q, expires_at=NOW + 6 * 3600)}, 'remaining_life_short'),
            'expiry_absent': ({'q': {k: v for k, v in AUTH_Q.items() if k != 'expires_at'}}, 'quote_schema_invalid'),
            'stale_quote': ({'q': dict(AUTH_Q, quoted_at=NOW - 121)}, 'stale_quote'),
            'unbound_quote': ({'args': dict(ARGS, quote_id='q-99999')}, 'quote_not_bound'),
            'current_stock_held': ({'inv': [{'sku': S1, 'unit': 'u1'}]}, 'stock_held'),
            'inventory_unknown': ({'inv': None}, 'current_inventory_unknown_or_malformed'),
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
        # Parent fixture correction: NOW is frozen; lease validation must use the same clock.
        clock = mock.patch.object(rt.time, 'time', return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)
        rg.RecurringLedger(self.root).initialize()
        self.facts = {'activated': True, 'gas_reserve_credits': 5, 'remaining_wei': '1', 'unresolved': [],
                      'skus': {s: {'next_cycle': 1, 'last_state': None, 'prior_sale_order': None} for s in (S1, S2, S3)},
                      'historical_sales': [['Gfb75cab6', 'A', 8019], ['Gee21123c', 'A', 11364]]}
        for name, fn in (('status', lambda r: self.facts), ('load_activation', lambda r: {}),
                         ('gas_reserve_credits', lambda r: 5)):
            p = mock.patch.object(rt, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def run_review(self, final_args, demand=True, strip_marker=False):
        sent, calls, hook = [], [], []

        def base(name, args):
            calls.append(args)
            return {'ok': False, 'error': 'inventory_unavailable'}          # market failure: native never pays

        def send(text):
            sent.append(text)
            if text.startswith(('DEMAND EVIDENCE', 'DEMAND RULES')):
                hook.append(rt.call_hook(self.root, dict(ARGS, demand_match=DM), base, print))
            else:
                if strip_marker:
                    ls = json.loads((self.root / rt.LEASE).read_text(encoding='utf-8'))
                    ls.pop('demand_first')
                    (self.root / rt.LEASE).write_text(json.dumps(ls), encoding='utf-8')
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

    def test_all_null_conditions_never_bypass_binding_no_native_call(self):
        dm = {'obs': ['d1'], 'sku': S1, 'grade': None, 'max_credits': None, 'min_life_s': None}
        out, sent, calls, hook = self.run_review([dict(ARGS, demand_match=dm)])
        self.assertEqual(hook[-1]['error'], 'recurring_demand:quote_binding_unavailable')
        self.assertEqual(hook[-1]['next_gate'], df.NEXT_GATE)
        self.assertEqual(calls, [])
        PROOF['review_all_null_conditions_held'] = {'outcome': out['outcome'], 'hook': hook[-1], 'native_calls': 0}

    def test_missing_lease_marker_during_demand_review_refused(self):
        out, sent, calls, hook = self.run_review([dict(ARGS, demand_match=DM)], strip_marker=True)
        self.assertEqual(hook[-1]['error'], 'recurring_demand:demand_marker_missing')
        self.assertEqual(calls, [])

    def test_rules_packet_states_no_comparable_price_and_abstain(self):
        out, sent, calls, hook = self.run_review([])
        rp = [t for t in sent if t.startswith('DEMAND RULES')][0]
        for lbl in ('other SKU or grade is NOT current SKU selling price or comparable', 'get fresh market price',
                    'no substitute', 'Strong actionable demand or abstain', 'no forced buy'):
            self.assertIn(lbl, rp)
        self.assertLessEqual(len(rp), 1500)
        self.assertIn('no forced buy', sent[-1])

    def test_substitute_sku_refused(self):
        out, sent, calls, hook = self.run_review([dict(ARGS, sku=S3, demand_match=dict(DM, sku=S1))])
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


def _h(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ActivationPin(unittest.TestCase):
    def test_demand_facts_sha_required_with_runtime_pins(self):
        t = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        (root / rt.STAGE).mkdir(parents=True)
        for f in ('recurring_trade_guard.py', 'recurring_trade_runtime.py', 'restock_price_integration.py', 'demand_facts.py',
                  'market_runtime.py'):
            (root / f).write_text('# fixture ' + f, encoding='utf-8')
        a = {'schema': rt.ACTIVATION_SCHEMA, 'mandate_id': rg.MANDATE_ID, 'accepted': True,
             'guard_sha256': _h(root / 'recurring_trade_guard.py'), 'runtime_sha256': _h(root / 'recurring_trade_runtime.py'),
             'b1_sha256': _h(root / 'restock_price_integration.py'), 'executor_logic_sha256': ['a' * 64],
             'init_id': rg.RecurringLedger(root).initialize(), 'demand_facts_sha256': _h(root / 'demand_facts.py'),
             'market_runtime_sha256': _h(root / 'market_runtime.py')}
        act = root / rt.ACTIVATION
        act.parent.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(rg, 'approval_matches', lambda p: True):
            act.write_text(json.dumps(a), encoding='utf-8')
            self.assertIsNotNone(rt.load_activation(root))
            (root / 'demand_facts.py').write_text('# edited after acceptance', encoding='utf-8')
            self.assertIsNone(rt.load_activation(root))                         # unpinned dependency edit -> inert
            (root / 'demand_facts.py').write_text('# fixture demand_facts.py', encoding='utf-8')
            act.write_text(json.dumps({k: v for k, v in a.items() if k != 'demand_facts_sha256'}), encoding='utf-8')
            self.assertIsNone(rt.load_activation(root))                         # old activation without the pin -> inert
            act.write_text(json.dumps(a), encoding='utf-8')
            (root / 'market_runtime.py').write_text('# context consumer edited', encoding='utf-8')
            self.assertIsNone(rt.load_activation(root))                         # unpinned consumer edit -> inert


class ReleaseCheck(unittest.TestCase):
    """apply_release check-only + tamper negatives in an isolated fake root; apply is never exercised."""
    def test_fake_root_check_and_tamper_negatives_backup_never_overwritten(self):
        spec = importlib.util.spec_from_file_location('apply_release_t', TASK / 'apply_release.py')
        ar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ar)
        t = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(t.cleanup)
        task, root = Path(t.name) / 'task', Path(t.name) / 'root'
        for rel in ar.BACKED_UP + ('recurring_trade_guard.py',):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text('orig ' + rel, encoding='utf-8')
        (task / 'candidate').mkdir(parents=True)
        for f in ar.FILES:
            (task / 'candidate' / f).write_text('cand ' + f, encoding='utf-8')
        (task / 'BASELINE.json').write_text(json.dumps({'files': {r: _h(root / r) for r in ar.BACKED_UP +
                                                                  ('recurring_trade_guard.py',)}}), encoding='utf-8')
        dfs = _h(task / 'candidate/demand_facts.py')
        man = {'sources': {'candidate/' + f: _h(task / 'candidate' / f) for f in ar.FILES},
               'baseline_sha256': _h(task / 'BASELINE.json'), 'activation_requires': {'demand_facts_sha256': dfs, 'runtime_sha256': _h(task / 'candidate/recurring_trade_runtime.py'),
                                       'market_runtime_sha256': _h(task / 'candidate/market_runtime.py')}}
        (task / 'MANIFEST.json').write_text(json.dumps(man), encoding='utf-8')
        self.assertEqual(ar.check(task, root)[0], [])
        urgent = root / (ar.EV + 'PARENT_RELEASE_URGENT.json')
        cases = {
            'release_input_drift:' + ar.EV + 'PARENT_RELEASE_URGENT.json': (urgent, 'tampered'),
            'candidate_drift:candidate/demand_facts.py': (task / 'candidate/demand_facts.py', 'tampered'),
            'baseline_file_drift': (task / 'BASELINE.json', '{"files": {}}'),
            'live_demand_facts_exists_with_other_bytes': (root / 'demand_facts.py', 'other'),
            'manifest_demand_pin_missing': (task / 'MANIFEST.json', json.dumps(dict(man, activation_requires={}))),
            'manifest_pin_missing:market_runtime_sha256': (task / 'MANIFEST.json', json.dumps(dict(
                man, activation_requires=dict(man['activation_requires'], market_runtime_sha256='0' * 64)))),
            'release_input_drift:market_runtime.py': (root / 'market_runtime.py', 'live drifted'),
        }
        got = {}
        for want, (p, data) in cases.items():
            orig = p.read_bytes() if p.exists() else None
            p.write_text(data, encoding='utf-8')
            got[want] = ar.check(task, root)[0]
            self.assertIn(want, got[want])
            p.write_bytes(orig) if orig is not None else p.unlink()
        self.assertEqual(ar.check(task, root)[0], [])
        bk = Path(t.name) / 'bk'
        self.assertIsNone(ar.backup(root, bk))
        saved = (bk / (ar.EV.replace('/', '__') + 'PARENT_RELEASE_URGENT.json.orig')).read_bytes()
        urgent.write_text('changed later', encoding='utf-8')
        self.assertEqual(ar.backup(root, bk), 'existing_backup_differs:' + ar.EV + 'PARENT_RELEASE_URGENT.json')
        self.assertEqual((bk / (ar.EV.replace('/', '__') + 'PARENT_RELEASE_URGENT.json.orig')).read_bytes(), saved)
        PROOF['release_tamper_negatives'] = got


class FakeRpcVertical(unittest.TestCase):
    """Isolated composition: validator over an authenticated FIXTURE quote (fields copied from the fixture market this
    test wrote + the native execute=false result q-1) -> existing test_c2_vertical.Vertical worker running the installed
    native tool, real recurring guard Signer (ephemeral key), FakeRpc. Kit fixture only; no market. The production
    bridge is still MISSING: the native execute=true re-quotes, so the paid quote id is compared and disclosed."""
    def vertical(self):
        sys.path.insert(0, str(TASK.parent))
        import test_c2_vertical as c2
        v = c2.Vertical('test_first_cycle_quote_pay_confirm_inventory_guard_evidence_then_same_cycle_no_double_pay')
        v.setUp()
        self.addCleanup(v.doCleanups)
        self.addCleanup(v.tearDown)
        return c2, v

    def quote(self, c2, v):
        v.set_market(offer=dict(v.state()['offer'], grade='A'))
        q = v.worker(dict(c2.ARGS, sku=c2.A, execute=False))
        self.assertEqual((q.get('state'), q.get('quote_id')), ('QUOTED', 'q-1'), q)
        off = v.state()['offer']
        facts = {'authenticated': True, 'quote_id': q['quote_id'], 'sku': c2.A, 'grade': off['grade'], 'credits': q['credits'],
                 'quoted_at': time.time(), 'quote_expires_at': off['expires_at'], 'expires_at': off['unit_expires_at']}
        lease = {'ids': {'d1': 'fixture-handler'}, 'prior': {s: None for s in rg.ELIGIBLE_SKUS_ORDERED}}
        dm = {'obs': ['d1'], 'sku': c2.A, 'grade': 'A', 'max_credits': q['credits'], 'min_life_s': 4 * 86400}
        args = dict(c2.ARGS, sku=c2.A, prior_settlement=None, quote_id='q-1')

        def gate(dm=dm, args=args, ledger='CLEAR'):
            return df.validate_demand_match(dm, args, lease, facts, v.state()['inventory'], ledger, time.time())
        return q, dm, args, gate

    def test_positive_one_raw_and_negatives_zero_raw(self):
        c2, v = self.vertical()
        q, dm, args, gate = self.quote(c2, v)
        neg = {'budget': gate(dm=dict(dm, max_credits=q['credits'] - 1)), 'grade': gate(dm=dict(dm, grade='B')),
               'expiry': gate(dm=dict(dm, min_life_s=6 * 86400)), 'ledger_UNKNOWN': gate(ledger='UNKNOWN'),
               'no_demand': gate(dm=None), 'typo_quote_id': gate(args=dict(args, quote_id='q-l')),
               'typo_prior': gate(args=dict(args, prior_settlement='o-typo'))}
        for k, why in neg.items():
            self.assertIsNotNone(why, k)                                       # refused -> worker never invoked
        self.assertEqual(v.rpc.raws, [])
        self.assertIsNone(gate())
        r = v.worker(dict(c2.ARGS, sku=c2.A))
        self.assertEqual(r.get('state'), 'SETTLED', r)
        self.assertEqual(len(v.rpc.raws), 1)
        paid = v.state()['confirmed'][0]['quote']
        PROOF['fakerpc_vertical'] = {'validated_fixture_quote_id': 'q-1', 'native_paid_quote_id': paid,
                                     'same_quote': paid == 'q-1', 'raw_tx_positive': len(v.rpc.raws), 'negatives': neg,
                                     'raw_tx_negatives': 0, 'bridge': 'MISSING in production; fixture only'}

    def test_market_failure_after_gate_zero_raw(self):
        c2, v = self.vertical()
        q, dm, args, gate = self.quote(c2, v)
        self.assertIsNone(gate())
        v.set_market(offer=None)
        r = v.worker(dict(c2.ARGS, sku=c2.A))
        self.assertFalse(r.get('ok'), r)
        self.assertEqual(v.rpc.raws, [])
        PROOF['fakerpc_market_failure'] = {'result_error': r.get('error'), 'raw_tx': 0}
