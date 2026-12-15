"""Phase equivalents for the affected35 suite after the activation-producer migration. Originals stay byte-unchanged
and are still run as-is (their raw results are preserved in logs/, not hidden).

SUPERSEDED (explicit):
 * test_parent_operational_scripts.test_exact_release_activation_uses_existing_init_and_preserves_cap exercises the
   historical ACTIVATE_URGENT producer, which writes no conditional/market/demand pins -> the candidate loader
   correctly refuses ('load_activation_none_after_write'). Replaced by ProducerPhase below (old producer -> migration).
 * test_parent_sold_journal_quote.test_verified_sold_permanent_signed_record_allows_unpaid_quote and
   test_c2_vertical.test_real_signed_sold_unit_journal_does_not_block_new_stock read the MUTABLE live journal
   (demand_checkout_records/, git-untracked) which gained a second real SIGNED unit u-249edf670599 (order
   o-bf5fce8d36aa). Replaced by SoldPhase / VerticalFrozen on immutable sha-pinned snapshots under fixtures/ with
   the real sealed-commitment + SIGNED-journal + checkout-hash proof path (rt.refresh_sale_proofs), unsold negative.

Env: MIGRATION_RUNTIME=candidate puts STAGE/candidate first on sys.path (candidate35 layout); default = ROOT."""
import contextlib, hashlib, io, json, os, shutil, subprocess, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch

M = Path(__file__).resolve().parent
T = M.parent
ROOT = T.parents[2]
HERE = ROOT / 'evaluation/recurring-trade-100'
SCRIPTS = ROOT.parents[2] / 'scripts/round4'
FX = M / 'fixtures'
sys.path[:0] = ([str(T / 'candidate')] if os.environ.get('MIGRATION_RUNTIME') == 'candidate' else []) + \
    [str(M), str(ROOT), str(HERE), str(SCRIPTS)]
import migrate_activation as mig  # noqa: E402
import recurring_trade_guard as rg  # noqa: E402

PROVENANCE = {   # immutable copies; source = FINAL saved snapshot (correction/fixtures 56f5...) + facts/ at capture
    'demand_checkout_records/Ge7c7a1f6.json': '8b3e6e905aad6726a4945d28d9a456a481758f8a0642f05b68cf25d46dd76a3f',
    'demand_checkout_records/Gee21123c.json': '56f5eb72b3d01e1a62394b07096d28d92369cc127dc63a104c1925d8247c0167',
    'demand_checkout_records/Gfb75cab6.json': 'e8e3a2236378fa16b7966108bcbfea69006b43ea9a4c98e6507173aeda14e94c',
    'facts/o-078658921177.json': '5f08fa7086032609bb71ef9e1b72ad43650d9dff96ebb1c71021174874c551be',
    'facts/o-ab31159149dd.json': '360f396785a46c5a1c9ac6dbd72c2492cb9659048dd5ab62af7a82f6d05a8ebc',
    'facts/o-bf5fce8d36aa.json': 'bd03de1486917e3125fd8f560e49bf2197c17b60113075701bde9ab6bcaf51c2',
    'facts/seq-14103.json': '360f396785a46c5a1c9ac6dbd72c2492cb9659048dd5ab62af7a82f6d05a8ebc',
    'facts/seq-16584.json': '0e233b92c04fecb9e9a1b2524d1832777d75c085a02f52f7cb55308117691acd',
    'VERIFIED_SOLD_UNITS.original2.json': '1c9df1e0777de8b31d305520570b2009fff6735e9f23341c12a2b0b161e137f2',
}
NEW_SALE = ('Gee21123c', 'u-249edf670599', 'o-bf5fce8d36aa')
DEPS = ('recurring_trade_guard.py', 'gas_budget_guard.py', 'restock_price_integration.py', 'tools/safe_restock_100/logic.py',
        'tools/.deprecated/safe_restock_100@5/logic.py', 'tools/demand_quote_guard_100/logic.py',
        'tools/demand_quote_guard_100/permission.yml', mig.OWNER_REL)


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


def probe(root, extra=''):
    code = ('import json,sys;sys.path[:0]=[sys.argv[1]];import recurring_trade_runtime as rt;'
            'a=rt.load_activation(sys.argv[1]);print(json.dumps({"ok":a is not None,"file":rt.__file__}))')
    p = subprocess.run([sys.executable, '-I', '-c', code, str(root)], capture_output=True, text=True, encoding='utf-8')
    if p.returncode or not p.stdout.strip():          # strict: an import/crash is never counted as a refusal
        raise AssertionError('probe crashed: ' + p.stderr[-600:])
    return json.loads(p.stdout.strip().splitlines()[-1])


def fixture_root():
    """Candidate-released root (raw copies) with a FRESH ledger, exactly like the original operational test."""
    root = Path(tempfile.mkdtemp(prefix='migp-')).resolve()
    for r in DEPS:
        (root / r).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / r, root / r)
    for f in mig.FILES:
        shutil.copyfile(T / 'candidate' / f, root / f)
    (root / mig.STAGE_REL / 'candidate').mkdir(parents=True)
    for f in mig.FILES:
        shutil.copyfile(T / 'candidate' / f, root / mig.STAGE_REL / 'candidate' / f)
    shutil.copyfile(T / 'SOURCE_MANIFEST.json', root / mig.STAGE_REL / 'SOURCE_MANIFEST.json')
    init = rg.RecurringLedger(root).initialize()
    return root, init


def fixture_pins(root):
    return {k: (mig.PROD[k][0], sha(root / mig.PROD[k][0])) for k in ('init_marker', 'ledger_db', 'owner_approval')}


def old_producer(root):
    """The ORIGINAL ACTIVATE_URGENT.py, unchanged, in a clean subprocess (ROOT/HERE pointed at the fixture)."""
    h = root / 'evaluation/recurring-trade-100'
    req = ('recurring_trade_guard.py', 'recurring_trade_runtime.py', 'restock_price_integration.py', 'tools/safe_restock_100/logic.py')
    (h / 'PARENT_PROVISIONED.json').write_text(json.dumps({'init_id': rg.RecurringLedger(root).init_id()}))
    (h / 'PARENT_RELEASE_URGENT.json').write_text(json.dumps({'accepted': True, 'files': {r: sha(root / r) for r in req}}))
    code = ('import importlib.util,sys,pathlib;r=pathlib.Path(sys.argv[2]);s=importlib.util.spec_from_file_location("a",sys.argv[1]);'
            'a=importlib.util.module_from_spec(s);s.loader.exec_module(a);a.ROOT=r;a.HERE=r/"evaluation/recurring-trade-100";sys.exit(a.main())')
    p = subprocess.run([sys.executable, '-I', '-c', code, str(HERE / 'ACTIVATE_URGENT.py'), str(root)],
                       capture_output=True, text=True, encoding='utf-8')
    return p.returncode, p.stdout


def migrate(tc, root, init):
    legacy = sha(root / mig.ACTIVATION_REL)
    kw = dict(pins=fixture_pins(root), init_id=init, legacy_sha=legacy)
    rep = mig.check(root, **kw)
    tc.assertEqual(rep['blockers'], [], rep['blockers'])
    ap = root / 'ap.json'
    ap.write_text(json.dumps(mig.approval_obj(rep, True)), encoding='utf-8')
    return mig.apply(root, ap, attest_no_live_actor=True, **kw), kw


class ProducerPhase(unittest.TestCase):
    def setUp(self):
        self.root, self.init = fixture_root()
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_old_producer_superseded_then_migration_activates_same_init_and_cap(self):
        owner0 = sha(self.root / mig.OWNER_REL)
        rc, out = old_producer(self.root)          # superseded phase reproduced, not hidden
        self.assertEqual((rc, json.loads(out)['reason']), (1, 'load_activation_none_after_write'))
        self.assertFalse(probe(self.root)['ok'])
        self.assertEqual(sha(self.root / mig.OWNER_REL), owner0)       # old producer stopped before flipping approval
        (rc, o), _ = migrate(self, self.root, self.init)
        self.assertEqual(rc, 0, o)
        self.assertTrue(probe(self.root)['ok'])
        l = rg.RecurringLedger(self.root)
        self.assertEqual((l.init_id(), l.snapshot()['spent_wei'], l.snapshot()['remaining_wei']), (self.init, 0, rg.CAP_WEI))
        self.assertEqual(o['post']['probe']['remaining_wei'], str(rg.CAP_WEI))
        self.assertEqual(sha(self.root / mig.OWNER_REL), owner0)       # no new owner approval
        # signer wiring with the migrated activation (as the original test did for the old producer)
        code = ('import sys;sys.path[:0]=[sys.argv[1],sys.argv[2],sys.argv[3]];import agent_kit,maroo,gas_budget_guard;'
                'import recurring_trade_runtime as rt;f=rt.signer(gas_budget_guard.guarded_signer(agent_kit.Signer),agent_kit.Signer);'
                's=f({"shop":maroo.Wallet.generate()},sys.argv[1]);'
                'print(type(s).__qualname__, s.recurring_ledger.init_id());s.http.shutdown();s.http.server_close()')
        p = subprocess.run([sys.executable, '-I', '-c', code, str(self.root), str(ROOT), str(SCRIPTS)],
                           capture_output=True, text=True, encoding='utf-8', timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        self.assertTrue(p.stdout.strip().endswith(self.init), p.stdout)

    def test_loader_negatives_missing_empty_tamper_crosssource_mismatched_init(self):
        old_producer(self.root)
        (rc, o), _ = migrate(self, self.root, self.init)
        self.assertEqual(rc, 0, o)
        act = self.root / mig.ACTIVATION_REL
        good = act.read_bytes()
        self.assertTrue(probe(self.root)['ok'])
        cases = {'empty': b'', 'not_json': b'{', 'accepted_false': None, 'mismatched_init': None,
                 'crosssource_helper': None, 'crosssource_wrapper_list': None, 'missing_conditional_key': None,
                 'legacy_producer_shape': None}
        for name in cases:
            a = json.loads(good)
            if name == 'accepted_false':
                a['accepted'] = False
            elif name == 'mismatched_init':
                a['init_id'] = 'f' * 32
            elif name == 'crosssource_helper':
                a['conditional_sha256'] = sha(ROOT / 'recurring_trade_runtime.py')     # another source's bytes
            elif name == 'crosssource_wrapper_list':
                a['conditional_logic_sha256'] = [mig.PROD['native'][1]]
            elif name == 'missing_conditional_key':
                del a['conditional_logic_sha256']
            elif name == 'legacy_producer_shape':
                a = {k: a[k] for k in ('schema', 'mandate_id', 'accepted', 'guard_sha256', 'runtime_sha256', 'b1_sha256',
                                       'executor_logic_sha256', 'init_id')}
            act.write_bytes(cases[name] if cases[name] is not None else json.dumps(a).encode())
            with self.subTest(name):
                self.assertFalse(probe(self.root)['ok'])
        act.unlink()
        self.assertFalse(probe(self.root)['ok'], 'missing')
        act.write_bytes(good)
        for rel in ('conditional_restock.py', 'market_runtime.py', 'demand_facts.py', 'recurring_trade_runtime.py',
                    'tools/demand_quote_guard_100/logic.py', 'recurring_trade_guard.py', 'restock_price_integration.py'):
            raw = (self.root / rel).read_bytes()
            (self.root / rel).write_bytes(raw + b'\n# tamper\n')
            with self.subTest(tamper=rel):
                self.assertFalse(probe(self.root)['ok'])
            (self.root / rel).write_bytes(raw)
        marker = self.root / mig.PROD['init_marker'][0]
        mraw = marker.read_bytes()
        m = json.loads(mraw)
        marker.write_text(json.dumps(dict(m, init_id='e' * 32)), encoding='utf-8')     # different ledger init
        self.assertFalse(probe(self.root)['ok'])
        marker.write_bytes(mraw)
        self.assertTrue(probe(self.root)['ok'])

    def test_migration_refusals(self):
        old_producer(self.root)
        legacy = sha(self.root / mig.ACTIVATION_REL)
        kw = dict(pins=fixture_pins(self.root), init_id=self.init, legacy_sha=legacy)
        rep = mig.check(self.root, **kw)
        ap = self.root / 'ap.json'
        for body, why in ((dict(mig.approval_obj(rep, False)), 'approval_not_accepted_true'),
                          (dict(mig.approval_obj(rep, True), binding_sha256='0' * 64), 'approval_binding_mismatch')):
            ap.write_text(json.dumps(body), encoding='utf-8')
            self.assertEqual(mig.apply(self.root, ap, attest_no_live_actor=True, **kw)[1]['refused'], why)
        self.assertEqual(mig.apply(self.root, self.root / 'absent.json', **kw)[1]['refused'], 'approval_unreadable')
        ap.write_text(json.dumps(mig.approval_obj(rep, True)), encoding='utf-8')
        self.assertEqual(mig.apply(self.root, ap, **kw)[1]['refused'], 'gate_marker_unreadable_actor_state_unknown')
        self.assertEqual(sha(self.root / mig.ACTIVATION_REL), legacy)
        for rel, blk in ((mig.OWNER_REL, 'sha_mismatch:owner_approval'), ('recurring_trade_guard.py', 'sha_mismatch:guard'),
                         (mig.PROD['init_marker'][0], 'init_id_changed'), ('conditional_restock.py', 'release_not_applied:conditional_restock.py')):
            raw = (self.root / rel).read_bytes()
            (self.root / rel).write_bytes(raw.replace(self.init.encode(), b'0' * 32) if 'init' in rel else raw + b'\n')
            with self.subTest(rel):
                self.assertTrue(any(b.startswith(blk) for b in mig.check(self.root, **kw)['blockers']), blk)
                self.assertEqual(mig.apply(self.root, ap, attest_no_live_actor=True, **kw)[0], 3)
            (self.root / rel).write_bytes(raw)
        self.assertEqual(sha(self.root / mig.ACTIVATION_REL), legacy)


def frozen_ok(tc):
    for rel, want in PROVENANCE.items():
        tc.assertEqual(sha(FX / rel), want, rel)


class SoldPhase(unittest.TestCase):
    """Phase equivalent of test_parent_sold_journal_quote (archived native @5 proof() reads VERIFIED + sale_proofs)."""
    def quote(self, root):
        import httpx
        sku = 'Gee21123c'
        raw = (ROOT / 'tools/safe_restock_100/logic.py').read_bytes()
        quote = {'quote': 'quote-fixture-parent', 'total': 5000, 'goods': 5000, 'storage': 0,
                 'units': [{'sku': sku, 'unit': 'u-parent-new-fixture', 'kind': 'food', 'expires_at': __import__('time').time() + 86400}],
                 'pay': {'wei': str(5000 * 10 ** 15), 'to': '0x' + '44' * 20, 'data': '0xab'}}

        class R:
            def __init__(self, code, body): self.status_code, self.body = code, body
            def json(self): return json.loads(json.dumps(self.body))

        def get(url, **kw):
            if url.endswith('/api/inventory'): return R(200, {'units': []})
            if url.endswith('/api/chain'): return R(200, {'credit_wei': 10 ** 15})
            raise AssertionError('unexpected GET')

        def post(url, **kw):
            self.assertTrue(url.endswith('/api/supply'))
            return R(402, quote)

        class Kit:
            testing = False; market = 'https://fixture.invalid'; name = 'kimchyoungman'
            def token(self, role): return 'fake-fixture-token'
            def pay(self, *a, **k): raise AssertionError('unpaid quote must never pay')
        ns = {'__name__': 'parent_native_fixture'}
        exec(compile(raw, 'native_current.py', 'exec'), ns)
        ns['httpx'] = types.SimpleNamespace(get=get, post=post)
        old = os.getcwd()
        try:
            os.chdir(root)
            with patch.object(httpx, 'get', get), patch.object(httpx, 'post', post):
                return ns['run']({'sku': sku, 'qty': 1, 'execute': False, 'expected_resale_credits': 11364,
                                  'gas_reserve_credits': 171, 'prior_settlement': None}, Kit())
        finally:
            os.chdir(old)

    def setUp(self):
        frozen_ok(self)
        self.root = Path(tempfile.mkdtemp(prefix='migs-')).resolve()
        self.addCleanup(shutil.rmtree, self.root, True)
        shutil.copytree(FX / 'demand_checkout_records', self.root / 'demand_checkout_records')
        shutil.copytree(FX / 'facts', self.root / 'facts')
        h = self.root / 'evaluation/recurring-trade-100'
        h.mkdir(parents=True)
        shutil.copyfile(FX / 'VERIFIED_SOLD_UNITS.original2.json', h / 'VERIFIED_SOLD_UNITS.json')
        shutil.copytree(ROOT / 'tools/.deprecated/safe_restock_100@5', self.root / 'tools/.deprecated/safe_restock_100@5')

    def refresh(self, facts_filter=None):
        import recurring_trade_runtime as rt
        from test_c2_vertical import real_rows
        rows, public = real_rows(self.root)
        if facts_filter:
            rows = [facts_filter(r) for r in rows]
        return rt.refresh_sale_proofs(self.root, public, lambda s: [next(x for x in rows if x['seq'] == s)])

    def test_original2_rows_only_reproduce_superseded_block(self):
        self.assertEqual(self.quote(self.root)['reason'], 'conflicting_offer')    # = preserved baseline failure

    def test_real_proof_path_then_quote_allowed(self):
        recs = self.refresh()
        self.assertIn(NEW_SALE[:2], {(r['sku'], r['unit']) for r in recs})
        new = next(r for r in recs if r['unit'] == NEW_SALE[1])
        self.assertEqual(new['order'], NEW_SALE[2])
        self.assertTrue(all(new[k] is True for k in ('sealed_commitment_verified', 'journal_binding_verified', 'checkout_hash_verified')))
        out = self.quote(self.root)
        self.assertTrue(out.get('ok'), out)

    def test_tampered_sealed_or_unsold_signed_still_blocks(self):
        def bad(r):
            r = json.loads(json.dumps(r))
            if r['data']['order'] == NEW_SALE[2]:
                r['data']['checkout_hash'] = 'X' + r['data']['checkout_hash'][1:]
            return r
        recs = self.refresh(bad)
        self.assertNotIn(NEW_SALE[:2], {(r['sku'], r['unit']) for r in recs})
        self.assertEqual(self.quote(self.root)['reason'], 'conflicting_offer')

    def test_unsold_signed_blocks_even_with_all_real_proofs(self):
        self.refresh()
        p = self.root / 'demand_checkout_records/Gee21123c.json'
        j = json.loads(p.read_text(encoding='utf-8'))
        j['reservations']['unsold-fixture'] = {'state': 'SIGNED', 'sku': 'Gee21123c', 'unit': 'u-unsold00001', 'jwt': 'x', 'payload': {}}
        p.write_text(json.dumps(j), encoding='utf-8')
        self.assertEqual(self.quote(self.root)['reason'], 'conflicting_offer')


try:
    import test_c2_vertical as c2
except Exception as e:                                # import failure is reported, never silently passes
    c2, C2_ERR = None, e

if c2 is not None:
    class VerticalFrozen(c2.Vertical):
        """Phase equivalent of test_c2_vertical: identical setUp/worker, journal+facts replaced by pinned snapshots."""
        def setUp(self):
            super().setUp()
            frozen_ok(self)
            for d in ('demand_checkout_records', 'facts'):
                shutil.rmtree(self.root / d)
                shutil.copytree(FX / d, self.root / d)

        def test_real_signed_sold_unit_journal_does_not_block_new_stock(self):
            rows, public = c2.real_rows(self.root)
            recs = c2.rt.refresh_sale_proofs(self.root, public, lambda s: [next(x for x in rows if x['seq'] == s)])
            self.assertEqual({(x['sku'], x['unit']) for x in recs},
                             {(c2.B, 'u-74c7fead8d43'), (c2.C, 'u-494435d25282'), NEW_SALE[:2]})
            self.assertIsNone(c2.rt.journal_block(self.root, c2.B))
            r = self.worker(dict(c2.ARGS, sku=c2.B))
            self.assertNotEqual(r.get('reason'), 'conflicting_offer', 'native2 blocks a verified sold SIGNED unit')
            self.assertEqual(r.get('state'), 'SETTLED', r)

        def test_frozen_unproven_new_signed_unit_blocks(self):
            (self.root / 'facts' / (NEW_SALE[2] + '.json')).unlink()
            rows, public = c2.real_rows(self.root)
            recs = c2.rt.refresh_sale_proofs(self.root, public, lambda s: [next(x for x in rows if x['seq'] == s)])
            self.assertNotIn(NEW_SALE[:2], {(x['sku'], x['unit']) for x in recs})
            self.assertEqual(c2.rt.journal_block(self.root, c2.B), 'unresolved_checkout_reservation')
            self.assertFalse(self.worker(dict(c2.ARGS, sku=c2.B)).get('ok'))

    for _n in [n for n in dir(c2.Vertical) if n.startswith('test_')]:
        if _n not in ('test_real_signed_sold_unit_journal_does_not_block_new_stock',):
            setattr(VerticalFrozen, _n, None)          # only the replaced test (+ negative) runs here; originals run in affected35
else:
    class VerticalFrozen(unittest.TestCase):
        def test_import(self):
            raise C2_ERR


if __name__ == '__main__':
    unittest.main(verbosity=2)
