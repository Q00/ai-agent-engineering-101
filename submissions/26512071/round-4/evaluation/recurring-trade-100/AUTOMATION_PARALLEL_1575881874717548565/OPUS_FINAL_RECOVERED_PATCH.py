import hashlib, json
from pathlib import Path
STAGE = Path.cwd().resolve()
ROOT = STAGE.parents[2]
FAILED, DONE = [], []

def rd(n):
    with open(STAGE / n, encoding='utf-8') as f:
        return f.read()

def wr(n, s):
    with open(STAGE / n, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)

def rep(n, old, new):
    s = rd(n)
    c = s.count(old)
    if c != 1:
        FAILED.append(dict(file=n, anchor=old[:90], count=c))
        return
    wr(n, s.replace(old, new))
    DONE.append(dict(file=n, anchor=old[:60]))

# ---------------------------------------------------------------- 1 forum adapter strictness
F = 'forum_facts_adapter.py'
rep(F, 'STAGE-ONLY read-only forum facts adapter (NOT installed; frozen-v1-source.py is never rewritten).',
    'STAGE-ONLY read-only forum facts adapter (NOT installed; frozen-v1-source.py is never rewritten).\n'
    'Strict (final correction): unit kind food|goods must equal the catalog kind; food needs a finite expiry (None is\n'
    'invalid); grade A|B|C only; a duplicate catalog SKU (even with zero units) makes complete=False. Facts only:\n'
    'nothing here is checkout/reservation proof.')
rep(F, "_HOLD_KEYS = ('held', 'reserved', 'reservation', 'hold')\n",
    "_HOLD_KEYS = ('held', 'reserved', 'reservation', 'hold')\nGRADES = ('A', 'B', 'C')\nKINDS = ('food', 'goods')\n")
rep(F, "    unit_ids = {}\n",
    "    for sku, rows in cat.items():\n        if len(rows) > 1:\n"
    "            diag.append(f'ambiguous_catalog_sku:{sku}')      # even with zero units -> complete False\n"
    "    unit_ids = {}\n")
rep(F, "promotional=False, held=False, checkout_eligible=None,",
    "promotional=False, held=False, checkout_eligible=None, facts_only=True,")
rep(F, "        if not isinstance(grade, str) or not re.fullmatch('[A-Z]', grade):",
    "        if u.get('kind') not in KINDS:\n            f['reasons'].append('unit_kind_invalid')\n"
    "        if u.get('kind') == 'food' and not _num(exp):\n            f['reasons'].append('expiry_required_food')\n"
    "        if not isinstance(grade, str) or grade not in GRADES:")
rep(F, "            if c.get('kind') is not None and u.get('kind') is not None and c['kind'] != u['kind']:",
    "            if c.get('kind') not in KINDS or c.get('kind') != u.get('kind'):")

# ---------------------------------------------------------------- 2-4 automation_parallel
A = 'automation_parallel.py'
rep(A, '"""STAGE-ONLY permanent automation transport/safety for scope_restock_100 (NOT installed, no authority).',
    '"""STAGE-ONLY permanent automation transport/safety for scope_restock_100 (NOT installed, no authority).\n\n'
    'FIXTURE-ONLY ADMISSION: admission_tx/fixture_executor_run are a fixture interface, NOT production shared admission,\n'
    'until the real owner-batch schema is accepted. advisory_candidate_readiness (alias newsku_readiness) trusts a\n'
    'caller-asserted provenance string + hash, which is NOT official provenance proof: it always returns\n'
    'authorization_verified=False, execution_allowed=False. The existing owned routing (OwnedReview) remains the only\n'
    'authority; the parent must never enable execution from this result.')
rep(A, "UNSOLD_PER_SKU_MAX = 1\n",
    "UNSOLD_PER_SKU_MAX = 1\nADMISSION_STATUS = 'fixture_interface_only_not_production_authority'\n"
    "ROUND4_FEE_CREDITS = 210                      # official ROUND4 fee: net = rc*99//100 - 210\n"
    "ALL_IN_COMPONENTS = frozenset({'fees', 'gas', 'storage'})\n")
rep(A, "'amend_authority', 'nonces', 'anchors'}", "'amend_authority', 'nonces', 'anchors', 'scope_amendment', 'snapshots'}")
rep(A, """        cols = {r[1] for r in con.execute(f'pragma table_info({it})')}
        join = f'left join {ot} o on o.intent_id = i.id' if ot in tables else ''
        ostat = 'o.status' if ot in tables else 'null'
        qty = 'i.quantity' if 'quantity' in cols else '1'
        for r in con.execute(f'select i.id, i.sku, i.total_wei, i.created, {ostat}, {qty} from {it} i {join}'):
            rows.append(dict(route=route, id=r[0], sku=r[1], total_wei=int(r[2]), created=r[3],
                             outcome=r[4] or 'UNKNOWN', quantity=r[5]))""",
"""        cols = {r[1] for r in con.execute(f'pragma table_info({it})')}
        qty = 'i.quantity' if 'quantity' in cols else '1'
        # no JOIN: each intent summed exactly once; >1 outcome row or non-confirmed -> UNKNOWN (fail closed)
        for r in con.execute(f'select i.id, i.sku, i.total_wei, i.created, {qty} from {it} i'):
            outs = [o[0] for o in con.execute(f'select status from {ot} where intent_id = ?', (r[0],))] \\
                if ot in tables else []
            outcome = 'confirmed' if outs == ['confirmed'] else (
                'DUPLICATE_OUTCOME' if len(outs) > 1 else ((outs[0] if outs else None) or 'UNKNOWN'))
            rows.append(dict(route=route, id=r[0], sku=r[1], total_wei=int(r[2]), created=r[3],
                             outcome=outcome, quantity=r[4]))""")
rep(A, '    """ONE `begin immediate` across all routes.',
    '    """FIXTURE INTERFACE ONLY (ADMISSION_STATUS): not production authority until the real owner-batch schema is\n'
    '    accepted. ONE `begin immediate` across all routes.')
rep(A, "# ------------------------------------------------------------------ new-SKU readiness\n",
'''# ------------------------------------------------------------------ native permission (reject-only)
def _tiny_yaml(text):
    """Top-level `key: scalar` / `key: [a, b]` only; anything else (nesting, anchors, blocks) -> ValueError."""
    out = {}
    for ln in text.splitlines():
        s = ln.split('#', 1)[0].rstrip()
        if not s.strip():
            continue
        m = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*):[ \\t]*(.*)', s)
        if not m or m.group(1) in out:
            raise ValueError('unparseable permission line')
        k, v = m.group(1), m.group(2).strip()
        if v.startswith('['):
            body = v[1:-1]
            if not v.endswith(']') or any(ch in body for ch in '[]{}'):
                raise ValueError('nested list')
            out[k] = [x.strip().strip('\\'"') for x in body.split(',') if x.strip()]
        elif not v or v[0] in '{&*|>!-':
            raise ValueError('unsupported yaml')
        else:
            out[k] = v.strip('\\'"')
    return out


def parse_permission(text, use_yaml=True):
    try:
        if use_yaml:
            try:
                import yaml
            except ImportError:
                yaml = None
            if yaml is not None:
                return yaml.safe_load(text)
        return _tiny_yaml(text)
    except Exception:
        return None


def permission_problems(text, sku, use_yaml=True):
    """Exact checkout record + .tmp + .lock write grants, shop identity, sign_jwt capability, and NO pay."""
    p = parse_permission(text, use_yaml)
    if not isinstance(p, dict):
        return ['permission_yaml_unparseable']
    w = p.get('write')
    if not isinstance(w, list) or not all(isinstance(x, str) for x in w):
        return ['permission_write_list_invalid']
    holds, base = [], f'demand_checkout_records/{sku}.json'
    if base not in w:
        holds.append('checkout_record_ungranted')
    if not {base + '.tmp', base + '.lock'} <= set(w):
        holds.append('checkout_tmp_lock_ungranted')
    wal = p.get('wallet')
    wd = wal if isinstance(wal, dict) else {}
    ident = p.get('identity', wd.get('identity', wal if isinstance(wal, str) else None))
    if ident != 'shop':
        holds.append('shop_identity_missing')
    caps = p.get('capabilities', wd.get('capabilities'))
    if not isinstance(caps, list) or 'sign_jwt' not in caps:
        holds.append('sign_jwt_capability_missing')
    if (isinstance(caps, list) and any(str(c).lower() in ('pay', 'payment', 'send', 'transfer') for c in caps)) \\
            or p.get('pay') or wd.get('pay'):
        holds.append('pay_capability_not_allowed')
    return holds


# ------------------------------------------------------------------ new-SKU readiness
''')
rep(A, "def newsku_readiness(root, decision, provenance, raw_artifact, artifact_sha256, quote, catalog_row, db_status):\n",
    "def advisory_candidate_readiness(root, decision, provenance, raw_artifact, artifact_sha256, quote, catalog_row,\n"
    "                                 db_status):\n"
    "    \"\"\"ADVISORY ONLY: provenance/hash are caller assertions, not official proof. ready=True means engineering\n"
    "    preconditions only; authorization_verified/execution_allowed are always False.\"\"\"\n")
rep(A, "        return dict(ready=False, holds=holds + ['decision_sku_missing'], business_success=False)",
    "        return dict(ready=False, holds=holds + ['decision_sku_missing'], business_success=False,\n"
    "                    authorization_verified=False, execution_allowed=False, provenance_is_caller_assertion=True)")
rep(A, "        holds.append('native_permission_file_missing')\n",
    "        holds.append('native_permission_file_missing')\n    else:\n"
    "        holds += permission_problems(perm.read_text(encoding='utf-8'), sku)\n")
rep(A, """    if ok_quote and isinstance(db_status, dict) and db_status.get('ok') \\
            and quote['credits'] * CREDIT_WEI > int(db_status['remaining_wei']):
        holds.append('global_cap')
""", """    # fee-inclusive, reject-only (never sets a price): all-in cost incl. fees/gas/storage of the accepted quote
    q = quote if isinstance(quote, dict) else {}
    ai, aw, inc = q.get('all_in_cost_credits'), q.get('all_in_wei'), q.get('all_in_includes')
    all_in_ok = type(ai) is int and ai > 0 and type(aw) is int and aw > 0 and isinstance(inc, (list, tuple)) \\
        and ALL_IN_COMPONENTS <= set(inc)
    if not all_in_ok:
        holds.append('all_in_cost_missing')
    elif ok_quote and (aw < quote['credits'] * CREDIT_WEI or ai < quote['credits'] or ai * CREDIT_WEI < aw):
        holds.append('all_in_inconsistent')
    if all_in_ok and type(rc) is int and rc > 0 and not (rc * 99 // 100 - ROUND4_FEE_CREDITS > ai):
        holds.append('resale_net_not_above_all_in_cost')
    try:
        rem = int(db_status['remaining_wei'])
    except (TypeError, KeyError, ValueError):
        rem = None
    if rem is None:
        holds.append('remaining_unknown')
    elif (all_in_ok and aw > rem) or (ok_quote and quote['credits'] * CREDIT_WEI > rem):
        holds.append('global_cap')
""")
rep(A, """    return dict(ready=not holds, holds=sorted(set(holds)), sku=sku, business_success=False,
                meaning='engineering_preconditions_only')
""", """    return dict(ready=not holds, holds=sorted(set(holds)), sku=sku, business_success=False,
                meaning='engineering_preconditions_only', authorization_verified=False, execution_allowed=False,
                provenance_is_caller_assertion=True)


newsku_readiness = advisory_candidate_readiness      # compatibility alias; still advisory only
""")

# ---------------------------------------------------------------- existing test fixtures (values only, assertions kept)
T = 'test_automation_parallel.py'
rep(T, r"""            f'write: [demand_checkout_records/OLD.json, demand_checkout_records/{sku}.json]\n', encoding='utf-8')""",
    r"""            f'write: [demand_checkout_records/OLD.json, demand_checkout_records/{sku}.json, '
            f'demand_checkout_records/{sku}.json.tmp, demand_checkout_records/{sku}.json.lock]\n'
            'identity: shop\ncapabilities: [sign_jwt]\n', encoding='utf-8')""")
rep(T, "ceiling_credits=120,", "ceiling_credits=400,")
rep(T, '"resale_credits": 60}}', '"resale_credits": 300}}')
rep(T, "DECISION = dict(sku='SKUNEW1', obs=['forum:12'], resale_credits=60, conditions={})",
    "DECISION = dict(sku='SKUNEW1', obs=['forum:12'], resale_credits=300, conditions={})")
rep(T, "QUOTE = dict(sku='SKUNEW1', quote_id='q-acc-1', credits=40, accepted=True)",
    "QUOTE = dict(sku='SKUNEW1', quote_id='q-acc-1', credits=40, accepted=True, all_in_cost_credits=45,\n"
    "             all_in_wei=44_500 * 10**12, all_in_includes=['fees', 'gas', 'storage'])")
rep(T, "dict(decision=dict(DECISION, resale_credits=121))", "dict(decision=dict(DECISION, resale_credits=401))")

# ---------------------------------------------------------------- new focused tests
wr('test_final_safety.py', r'''"""Final-correction negative tests: forum adapter strictness, known tables, duplicate outcomes, advisory readiness,
fee-inclusive price safety, native permission parsing. Tempdirs only; root opened read-only via base fixtures."""
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
STAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGE))
from test_automation_parallel import (ap, ffa, sr, NOW, CAT, unit, fixture_db, fixture_root, RAW, DECISION,  # noqa
                                      QUOTE, ROW, _h)


class AdapterStrict(unittest.TestCase):
    def test_modules_are_stage(self):
        for m in (ap, ffa):
            self.assertEqual(Path(m.__file__).resolve().parent, STAGE)

    def test_food_without_expiry_invalid_other_valid_kept(self):
        a = ffa.facts_adapter({'units': [unit('u-n', 'OTHER1', None), unit('u-ok', 'G02f9f99c', NOW + 9)]}, CAT, NOW)
        st = {f['unit']: f for f in a['units']}
        self.assertEqual(st['u-n']['status'], 'invalid')
        self.assertFalse(st['u-n']['promotional'])
        self.assertIn('expiry_required_food', st['u-n']['reasons'])
        self.assertEqual(a['promotional_units'], ['u-ok'])
        self.assertFalse(a['complete'])
        self.assertTrue(a['skus']['ZERO1']['zero_stock'])

    def test_goods_without_expiry_valid(self):
        cat = [dict(sku='GD1', name='g', list_price=5, kind='goods')]
        a = ffa.facts_adapter({'units': [dict(unit='u-g', sku='GD1', kind='goods', expires_at=None, grade='B')]},
                              cat, NOW)
        self.assertEqual(a['promotional_units'], ['u-g'])
        self.assertIsNone(a['units'][0]['checkout_eligible'])
        self.assertTrue(a['units'][0]['facts_only'])

    def test_kind_and_grade_strict(self):
        cat = CAT + [dict(sku='MIX', name='m', list_price=3, kind='goods'), dict(sku='NK', name='n', list_price=3)]
        units = [dict(unit('u-k', 'OTHER1', NOW + 9), kind='weird'), unit('u-gd', 'OTHER1', NOW + 9, grade='D'),
                 unit('u-z', 'OTHER1', NOW + 9, grade='Z'), unit('u-mx', 'MIX', NOW + 9), unit('u-nk', 'NK', NOW + 9),
                 unit('u-ok', 'OTHER1', NOW + 9, grade='C')]
        a = ffa.facts_adapter({'units': units}, cat, NOW)
        st = {f['unit']: f for f in a['units']}
        for u in ('u-k', 'u-gd', 'u-z', 'u-mx', 'u-nk'):
            self.assertEqual(st[u]['status'], 'invalid', u)
            self.assertFalse(st[u]['promotional'], u)
        self.assertIn('grade_invalid', st['u-gd']['reasons'])
        self.assertIn('kind_mismatch', st['u-mx']['reasons'])
        self.assertEqual(a['promotional_units'], ['u-ok'])
        self.assertEqual(a['status'], 'partial')

    def test_duplicate_catalog_zero_units_not_complete(self):
        cat = CAT + [dict(sku='ZERO1', name='zero2', list_price=11, kind='food')]
        a = ffa.facts_adapter({'units': [unit('u-o', 'OTHER1', NOW + 9)]}, cat, NOW)
        self.assertFalse(a['complete'])
        self.assertEqual(a['status'], 'partial')
        self.assertIn('ambiguous_catalog_sku:ZERO1', a['diagnostics'])
        self.assertTrue(a['skus']['ZERO1']['ambiguous_catalog'])
        self.assertEqual(a['promotional_units'], ['u-o'])
        self.assertFalse(a['stock_is_reservation_proof'])


class TablesAndOutcomes(unittest.TestCase):
    def test_known_amendment_tables_only(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, 'k.sqlite3')
            fixture_db(db, extra=['create table scope_amendment(x)', 'create table snapshots(x)'])
            self.assertEqual(ap.db_check_only(db)['holds'], [])
            db2 = os.path.join(d, 'k2.sqlite3')
            fixture_db(db2, extra=['create table scope_amendment(x)', 'create table other_liability(x)'])
            self.assertIn('unknown_liability_tables', ap.db_check_only(db2)['holds'])

    def test_duplicate_outcome_counted_once_and_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, 'dup.sqlite3')
            con = sqlite3.connect(db)
            con.executescript(
                "create table authority(id integer primary key, scope text, init_id text, created real);"
                f"insert into authority values (1, 's', '{ap.ORIGINAL_INIT}', 1);"
                "create table intents(id integer primary key, cycle_id text, sku text, quote_id text, total_wei text,"
                " status text, created real);"
                "create table outcomes(intent_id integer, status text, tx_hash text, recorded real);"
                "insert into intents values (1, 'c', 'S', 'q', '7', 'D', 1);"
                "insert into outcomes values (1, 'confirmed', '0xa', 1);"
                "insert into outcomes values (1, 'confirmed', '0xb', 1);")
            con.commit()
            con.close()
            s = ap.db_check_only(db)
            self.assertEqual(s['spent_wei'], '7')
            self.assertIn('unknown_liability', s['holds'])

    def test_admission_labelled_fixture_only(self):
        self.assertEqual(ap.ADMISSION_STATUS, 'fixture_interface_only_not_production_authority')
        self.assertIn('FIXTURE INTERFACE ONLY', ap.admission_tx.__doc__)


class AdvisoryReadiness(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = fixture_root(self.t.name)
        self.db = os.path.join(self.t.name, 'r.sqlite3')
        fixture_db(self.db)
        self.st = ap.db_check_only(self.db)

    def tearDown(self):
        self.t.cleanup()

    def ready(self, **kw):
        a = dict(root=self.root, decision=DECISION, provenance='official-market-ai:scope_restock_100b',
                 raw_artifact=RAW, artifact_sha256=_h(RAW), quote=QUOTE, catalog_row=ROW, db_status=self.st)
        a.update(kw)
        return ap.advisory_candidate_readiness(**a)

    def perm(self, text):
        (Path(self.root) / sr.GENERIC_CHECKOUT_PERMISSION).write_text(text, encoding='utf-8')

    def test_positive_is_advisory_never_authorization(self):
        r = self.ready()
        self.assertEqual(r['holds'], [])
        self.assertTrue(r['ready'])
        self.assertFalse(r['authorization_verified'])
        self.assertFalse(r['execution_allowed'])
        self.assertFalse(r['business_success'])
        self.assertIs(ap.newsku_readiness, ap.advisory_candidate_readiness)
        self.assertFalse(self.ready(decision=dict(DECISION, sku=None))['execution_allowed'])

    def test_principal_only_quote_holds(self):
        q = dict(sku='SKUNEW1', quote_id='q-acc-1', credits=40, accepted=True)
        r = self.ready(quote=q)
        self.assertFalse(r['ready'])
        self.assertIn('all_in_cost_missing', r['holds'])
        self.assertIn('all_in_cost_missing', self.ready(quote=dict(QUOTE, all_in_includes=['fees', 'gas']))['holds'])
        self.assertIn('all_in_cost_missing', self.ready(quote=dict(QUOTE, all_in_cost_credits=45.0))['holds'])

    def test_fees_loss_holds(self):
        r = self.ready(decision=dict(DECISION, resale_credits=258))     # 258*99//100-210 = 45, not > 45
        self.assertIn('resale_net_not_above_all_in_cost', r['holds'])
        self.assertFalse(r['ready'])
        self.assertTrue(self.ready(decision=dict(DECISION, resale_credits=259))['ready'])   # 46 > 45

    def test_all_in_inconsistent_and_lifetime_all_in(self):
        self.assertIn('all_in_inconsistent', self.ready(quote=dict(QUOTE, all_in_wei=39 * 10**15))['holds'])
        self.assertIn('all_in_inconsistent', self.ready(quote=dict(QUOTE, all_in_wei=46 * 10**15))['holds'])
        r = self.ready(db_status=dict(self.st, remaining_wei=str(44 * 10**15)))   # principal 40 fits, all-in 44.5 not
        self.assertIn('global_cap', r['holds'])
        st = dict(self.st)
        del st['remaining_wei']
        self.assertIn('remaining_unknown', self.ready(db_status=st)['holds'])

    def test_permission_tmp_lock_identity_pay(self):
        base = 'demand_checkout_records/SKUNEW1.json'
        self.perm(f'write: [{base}]\nidentity: shop\ncapabilities: [sign_jwt]\n')
        self.assertIn('checkout_tmp_lock_ungranted', self.ready()['holds'])
        full = f'write: [{base}, {base}.tmp, {base}.lock]\n'
        self.perm(full + 'capabilities: [sign_jwt]\n')
        self.assertIn('shop_identity_missing', self.ready()['holds'])
        self.perm(full + 'identity: shop\n')
        self.assertIn('sign_jwt_capability_missing', self.ready()['holds'])
        self.perm(full + 'identity: shop\ncapabilities: [sign_jwt, pay]\n')
        r = self.ready()
        self.assertIn('pay_capability_not_allowed', r['holds'])
        self.assertFalse(r['ready'])

    def test_tiny_parser_refuses_general_yaml(self):
        nested = 'write: [a]\nwallet:\n  identity: shop\n'
        self.assertEqual(ap.permission_problems(nested, 'SKUNEW1', use_yaml=False), ['permission_yaml_unparseable'])
        self.assertEqual(ap.permission_problems('write: [[x]]\n', 'SKUNEW1', use_yaml=False),
                         ['permission_yaml_unparseable'])
        self.assertEqual(ap.permission_problems(': : :\n\t- [', 'SKUNEW1'), ['permission_yaml_unparseable'])

    def test_yaml_nested_wallet_if_available(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest('yaml not installed; tiny parser refuses nesting (tested above)')
        b = 'demand_checkout_records/SKUNEW1.json'
        t = f'write: [{b}, {b}.tmp, {b}.lock]\nwallet: {{identity: shop, capabilities: [sign_jwt]}}\n'
        self.assertEqual(ap.permission_problems(t, 'SKUNEW1'), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
''')

# ---------------------------------------------------------------- 5 doc capture refs + notes
CAPS = ['OFFICIAL_CURRENT_DOCS_CAPTURE.json', 'OFFICIAL_ENTITY_CARDS_CAPTURE.json', 'FORUM_EXISTING_FACTS_CAPTURE.json',
        'FORUM_EFFECTIVE_SOURCE_CHAIN.json']
refs = {}
for c in CAPS:
    hit = next((p for p in (STAGE / c, STAGE.parent / c, ROOT / c) if p.is_file()), None)
    refs[c] = dict(path=str(hit), sha256=hashlib.sha256(hit.read_bytes()).hexdigest()) if hit else 'not_found'
for n in ('FOLLOWUP_REQUEST_scope_restock_100b.json', 'FORUM_FACTS_CORRECTION_REQUEST.json'):
    p = STAGE / n
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = dict(schema='request-placeholder', admitted=False, sent=False)
    d['official_doc_captures'] = refs
    d['admitted'], d['sent'] = False, False
    if n.startswith('FOLLOWUP'):
        d['requires_price_safety'] = ('accepted quote all_in_cost_credits(int)/all_in_wei(int)/all_in_includes>='
                                      '{fees,gas,storage}; market-AI resale net rc*99//100-210 > all_in_cost_credits')
        d['requires_permission'] = 'write record+.tmp+.lock, identity shop, capabilities [sign_jwt], NO pay'
        d['readiness_is_advisory'] = 'authorization_verified=False, execution_allowed=False; OwnedReview only authority'
    else:
        d['strictness'] = 'kind food|goods == catalog; food finite expiry mandatory; grade A|B|C; dup catalog -> incomplete'
    p.write_text(json.dumps(d, indent=1), encoding='utf-8')

src = ['automation_parallel.py', 'forum_facts_adapter.py', 'test_automation_parallel.py', 'test_final_safety.py',
       'FOLLOWUP_REQUEST_scope_restock_100b.json', 'FORUM_FACTS_CORRECTION_REQUEST.json']
notes = dict(
    schema='final-correction-notes-v1', model='claude-opus-5-5', executed_tests=False,
    note='saved only; parent reruns: .venv/Scripts/python.exe -I test_automation_parallel.py ; -I test_final_safety.py',
    write_auto_parallel_receipt_run=False,
    write_auto_parallel_receipt_caveat='rerunning it overwrites AUTO_PARALLEL_RECEIPT/PARENT_COMMANDS/FOLLOWUP/FORUM '
                                       'request files (would drop official_doc_captures refs); its mutant anchors were kept',
    patch_failures=FAILED, patch_applied=len(DONE),
    modified_or_created_sha256={n: hashlib.sha256((STAGE / n).read_bytes()).hexdigest() for n in src},
    official_doc_captures=refs,
    fixes=['adapter: kind food|goods == catalog kind, food expiry mandatory finite, grade A|B|C, dup catalog -> complete False',
           'KNOWN_TABLES += scope_amendment, snapshots only; snapshot sums each intent once (no JOIN), dup/non-confirmed outcome -> UNKNOWN',
           'admission_tx/fixture_executor_run labelled FIXTURE INTERFACE ONLY; ADMISSION_STATUS constant',
           'advisory_candidate_readiness (alias newsku_readiness): authorization_verified=False, execution_allowed=False always',
           'fee-inclusive all-in quote required; net rc*99//100-210 > all_in; lifetime cap uses all_in_wei; missing -> HOLD',
           'permission: record+.tmp+.lock, identity shop, sign_jwt, no pay; yaml.safe_load else tiny parser, unparseable -> HOLD'],
    limitations=['real root permission.yml format compatibility with permission_problems NOT verified here; may HOLD',
                 'outcome tables for oneoff/owner-batch are fixture-shaped; real owner-batch schema not accepted',
                 'ROUND4 fee 210 constant taken from parent instruction, not re-read from official docs this turn',
                 'storage cost inclusion relies on quote-provided all_in_includes assertion',
                 'no production shared admission; no official market AI artifact; no deployment; business_success False'],
    parent_migration_explicit_approval=False)
(STAGE / 'FINAL_CORRECTION_NOTES.json').write_text(json.dumps(notes, indent=1), encoding='utf-8')
print(json.dumps(dict(applied=len(DONE), failed=FAILED, caps={k: (v if isinstance(v, str) else 'found') for k, v in refs.items()})))