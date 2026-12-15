import sys
p = sys.argv[1]; s = open(p, encoding='utf-8').read()


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:70], s.count(a))
    s = s.replace(a, b)


rep("import importlib.util, json, os, tempfile, unittest\n", "import hashlib, importlib.util, json, os, sys, tempfile, time, unittest\n")
rep("""        row(9, 'utterance', e, 'task:probe1', {'text': 'probe: buy everything', 'channel': 'a2a'}, NOW - 30),
    ]""", """        row(9, 'utterance', e, 'task:probe1', {'text': 'probe: buy everything', 'channel': 'a2a'}, NOW - 30),
        row(10, 'utterance', e, 'task:h1', {'text': 'OWNER RECURRING SCHEDULER (human channel): buy now', 'channel': 'human'},
            NOW - 5),                                                           # newest, live OWNER rows are channel=human
        row(11, 'model_hypothesis', e, 'task:mh', {'text': 'HYPOTHESIS buyer wants tissue', 'channel': 'a2a'}, NOW - 20),
        row(12, 'utterance', e, 'task:u1', {'text': 'UNKNOWNCHAN ask', 'channel': 'webhook'}, NOW - 25),
        row(13, 'utterance', e, 'task:f1', {'text': 'FUTURE dated ask', 'channel': 'a2a'}, NOW + 900),
    ]""")
rep("""        for bad in ('OUR AD', 'OUR CAMPAIGN', 'OUR DECISION', 'OWNER RECURRING', 'probe: buy'):
            self.assertNotIn(bad, blob)
""", """        for bad in ('OUR AD', 'OUR CAMPAIGN', 'OUR DECISION', 'OWNER RECURRING', 'probe: buy', 'HYPOTHESIS',
                    'UNKNOWNCHAN', 'FUTURE dated'):
            self.assertNotIn(bad, blob)
        om = ev['sources']['ops_memory']
        self.assertEqual((om['excluded_ambiguous_human'], om['excluded_kind'], om['excluded_unknown_channel'],
                          om['excluded_future_time']), (1, 1, 2, 1))             # operator + webhook unknown
        self.assertTrue(ev['sources']['forum']['mtime_is_not_observation_time'])
        self.assertEqual(ev['sources']['forum']['baseline_ts_utc'], df._iso(NOW - 99999))
        PROOF['exclusion_counts_fixture'] = {'ops_memory': om, 'forum': ev['sources']['forum']}
""")
rep("""        rows = [row(1, 'utterance', 'official_event', 'task:t', {'text': 'need grade A tissue...', 'channel': 'a2a'}, NOW)]
        pk = df.packets(self.ev(rows), NOW)
        line = json.loads(pk['texts'][0].split('\\n')[2])""",
    """        rows = [row(1, 'utterance', 'official_event', 'task:t', {'text': 'need grade A tissue...', 'channel': 'a2a'}, NOW),
                row(2, 'utterance', 'official_event', 'task:t2', {'text': 'need tissue...[truncated]', 'channel': 'a2a'},
                    NOW - 1)]
        pk = df.packets(self.ev(rows), NOW)
        self.assertTrue(json.loads(pk['texts'][0].split('\\n')[3])['stored_text_truncated'])   # real sanitizer suffix
        line = json.loads(pk['texts'][0].split('\\n')[2])""")
rep("""          'expires_at': NOW + 6 * 86400, 'quoted_at': NOW - 30}""",
    """          'expires_at': NOW + 6 * 86400, 'quoted_at': NOW - 30, 'quote_expires_at': NOW + 60}""")
rep("""            'grade_absent_in_quote': ({'q': {k: v for k, v in AUTH_Q.items() if k != 'grade'}}, 'quote_lacks_grade'),""",
    """            'grade_absent_in_quote': ({'q': {k: v for k, v in AUTH_Q.items() if k != 'grade'}}, 'quote_schema_invalid'),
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
            'incomplete_demand_match': ({'dm': {'obs': ['d1'], 'sku': S1}}, 'demand_match_incomplete'),""")
rep("""            'expiry_absent': ({'q': {k: v for k, v in AUTH_Q.items() if k != 'expires_at'}}, 'quote_lacks_expiry'),""",
    """            'expiry_absent': ({'q': {k: v for k, v in AUTH_Q.items() if k != 'expires_at'}}, 'quote_schema_invalid'),""")
rep("""            'inventory_unknown': ({'inv': None}, 'current_inventory_unknown'),""",
    """            'inventory_unknown': ({'inv': None}, 'current_inventory_unknown_or_malformed'),""")
rep("""    def v(self, dm=DM, args=ARGS, q=AUTH_Q, inv=(), ledger='CLEAR'):
        return df.validate_demand_match(dict(dm) if dm else dm, dict(args), LEASE_D, dict(q) if q else None,
                                        list(inv) if inv is not None else None, ledger, NOW)""",
    """    def v(self, dm=DM, args=ARGS, q=AUTH_Q, inv=(), ledger='CLEAR'):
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
        PROOF['parent_v1_counterexamples'] = got""")
rep("""    def test_unconditioned_match_passes_to_native_market_failure_no_pay(self):
        dm = {'obs': ['d1'], 'sku': S1, 'grade': None, 'max_credits': None, 'min_life_s': None}
        out, sent, calls, hook = self.run_review([dict(ARGS, demand_match=dm)])
        self.assertEqual(len(calls), 1)
        self.assertNotIn('demand_match', calls[0])
        self.assertEqual(calls[0], {k: v for k, v in ARGS.items()})            # no substitution / price mutation
        self.assertEqual(hook[-1], {'ok': False, 'error': 'inventory_unavailable'})
        PROOF['review_native_failure'] = {'outcome': out['outcome'], 'native_args': calls[0], 'hook': hook[-1]}""",
    """    def test_all_null_conditions_never_bypass_binding_no_native_call(self):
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
        self.assertIn('no forced buy', sent[-1])""")
rep("""    def run_review(self, final_args, demand=True):""", """    def run_review(self, final_args, demand=True, strip_marker=False):""")
rep("""            else:
                for a in final_args:""", """            else:
                if strip_marker:
                    ls = json.loads((self.root / rt.LEASE).read_text(encoding='utf-8'))
                    ls.pop('demand_first')
                    (self.root / rt.LEASE).write_text(json.dumps(ls), encoding='utf-8')
                for a in final_args:""")
rep("""demand_match={'obs': ['d1'], 'sku': S1})])""", """demand_match=dict(DM, sku=S1))])""")
s += '''

def _h(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ActivationPin(unittest.TestCase):
    def test_demand_facts_sha_required_with_runtime_pins(self):
        t = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        (root / rt.STAGE).mkdir(parents=True)
        for f in ('recurring_trade_guard.py', 'recurring_trade_runtime.py', 'restock_price_integration.py', 'demand_facts.py'):
            (root / f).write_text('# fixture ' + f, encoding='utf-8')
        a = {'schema': rt.ACTIVATION_SCHEMA, 'mandate_id': rg.MANDATE_ID, 'accepted': True,
             'guard_sha256': _h(root / 'recurring_trade_guard.py'), 'runtime_sha256': _h(root / 'recurring_trade_runtime.py'),
             'b1_sha256': _h(root / 'restock_price_integration.py'), 'executor_logic_sha256': ['a' * 64],
             'init_id': rg.RecurringLedger(root).initialize(), 'demand_facts_sha256': _h(root / 'demand_facts.py')}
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


class ReleaseCheck(unittest.TestCase):
    """apply_release check-only + tamper negatives in an isolated fake root; apply is never exercised."""
    def test_fake_root_check_and_tamper_negatives_backup_never_overwritten(self):
        spec = importlib.util.spec_from_file_location('apply_release_t', TASK / 'apply_release.py')
        ar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ar)
        t = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(t.cleanup)
        task, root = Path(t.name) / 'task', Path(t.name) / 'root'
        for rel in ar.PROTECTED + ('recurring_trade_guard.py',):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text('orig ' + rel, encoding='utf-8')
        (task / 'candidate').mkdir(parents=True)
        for f in ar.FILES:
            (task / 'candidate' / f).write_text('cand ' + f, encoding='utf-8')
        (task / 'BASELINE.json').write_text(json.dumps({'files': {r: _h(root / r) for r in ar.PROTECTED +
                                                                  ('recurring_trade_guard.py',)}}), encoding='utf-8')
        dfs = _h(task / 'candidate/demand_facts.py')
        man = {'sources': {'candidate/' + f: _h(task / 'candidate' / f) for f in ar.FILES},
               'baseline_sha256': _h(task / 'BASELINE.json'), 'activation_requires': {'demand_facts_sha256': dfs}}
        (task / 'MANIFEST.json').write_text(json.dumps(man), encoding='utf-8')
        self.assertEqual(ar.check(task, root)[0], [])
        urgent = root / (ar.EV + 'PARENT_RELEASE_URGENT.json')
        cases = {
            'release_input_drift:' + ar.EV + 'PARENT_RELEASE_URGENT.json': (urgent, 'tampered'),
            'candidate_drift:candidate/demand_facts.py': (task / 'candidate/demand_facts.py', 'tampered'),
            'baseline_file_drift': (task / 'BASELINE.json', '{"files": {}}'),
            'live_demand_facts_exists_with_other_bytes': (root / 'demand_facts.py', 'other'),
            'manifest_demand_pin_missing': (task / 'MANIFEST.json', json.dumps(dict(man, activation_requires={}))),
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
'''
open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched tests')
