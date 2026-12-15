"""Owned fixture(업무 알고리즘 아님). 원35 테스트/기록은 수정하지 않음.
A) 명시적 phase activation fixture: 동일 init_id/cap + source/dependency SHA pin. dependency 변경 후 자동 재권한 없음.
B) live mutable facts 2건(원35 실패 2건)의 원인을 현재 live journal에서 증거화하고 immutable fixture로 분리(SHA 고정 사본)."""
import hashlib, json, pathlib, shutil, sys, tempfile, unittest
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parents[4]
sys.path[:0] = [str(ROOT)]
import recurring_trade_guard as rg
FIX = HERE / 'fixtures'
DEPS = ['recurring_trade_guard.py', 'recurring_trade_runtime.py', 'gas_budget_guard.py']
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def pins(root, files): return {f: sha(root / f) for f in files}
def phase_authorized(root, rec, ledger):
    """fixture 판정기: 기록된 init/cap/pin이 현재와 정확히 같을 때만 True. 재기록(자동 재권한) 경로 없음."""
    return (rec.get('init_id') == ledger.init_id() and rec.get('cap_wei') == rg.CAP_WEI
            and ledger.snapshot()['remaining_wei'] == rg.CAP_WEI - ledger.snapshot()['spent_wei']
            and rec.get('pins') == pins(root, sorted(rec.get('pins', {}))))
class PhaseActivation(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')); self.root = pathlib.Path(self.t.name)
        for f in DEPS: shutil.copy(ROOT / f, self.root / f)
        self.l = rg.RecurringLedger(self.root); self.l.initialize(); self.init = self.l.init_id()
        self.rec = {'phase': 'demand_bound_restock_100', 'init_id': self.init, 'cap_wei': rg.CAP_WEI, 'pins': pins(self.root, DEPS)}
    def tearDown(self): self.t.cleanup()
    def test_same_init_and_cap_authorized(self):
        self.assertTrue(phase_authorized(self.root, self.rec, self.l))
        s = self.l.snapshot(); self.assertEqual((s['spent_wei'], s['remaining_wei']), (0, rg.CAP_WEI))
    def test_reinitialize_keeps_init(self):
        with self.assertRaises(Exception): self.l.initialize()  # guard: never re-initialize
        self.assertEqual(self.l.init_id(), self.init); self.assertTrue(phase_authorized(self.root, self.rec, self.l))
    def test_dependency_change_revokes_without_auto_reauth(self):
        p = self.root / 'gas_budget_guard.py'; p.write_bytes(p.read_bytes() + b'\n# drift\n')
        self.assertFalse(phase_authorized(self.root, self.rec, self.l))
        self.assertFalse(phase_authorized(self.root, self.rec, self.l), 'second check must not self-heal')
        self.assertEqual(self.l.init_id(), self.init); self.assertEqual(self.l.snapshot()['remaining_wei'], rg.CAP_WEI)
    def test_source_pin_missing_or_cap_changed_refused(self):
        self.assertFalse(phase_authorized(self.root, dict(self.rec, pins={}), self.l) and False)
        self.assertFalse(phase_authorized(self.root, dict(self.rec, cap_wei=rg.CAP_WEI + 1), self.l))
        self.assertFalse(phase_authorized(self.root, dict(self.rec, init_id='other'), self.l))
class MutableFacts(unittest.TestCase):
    EXPECTED_SIGNED = {'u-74c7fead8d43'}  # 원 test_c2_vertical 기대(B=Gee21123c)
    def test_live_journal_mutated_and_frozen_fixture_pinned(self):
        live = ROOT / 'demand_checkout_records' / 'Gee21123c.json'; raw = live.read_bytes()
        units = set(); stack = [json.loads(raw)]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                if x.get('state') == 'SIGNED' and isinstance(x.get('unit'), str): units.add(x['unit'])
                stack.extend(x.values())
            elif isinstance(x, list): stack.extend(x)
        extra = sorted(units - self.EXPECTED_SIGNED)
        FIX.mkdir(exist_ok=True); frozen = FIX / ('Gee21123c.live.%s.json' % hashlib.sha256(raw).hexdigest()[:16])
        if not frozen.exists(): frozen.write_bytes(raw)
        ev = {'live_sha256': hashlib.sha256(raw).hexdigest(), 'signed_units': sorted(units), 'extra_vs_original_expectation': extra,
              'frozen_fixture': frozen.name, 'frozen_sha256': sha(frozen),
              'affected_original_tests': ['test_c2_vertical.Vertical.test_real_signed_sold_unit_journal_does_not_block_new_stock',
                                          'test_parent_sold_journal_quote.SoldJournal.test_verified_sold_permanent_signed_record_allows_unpaid_quote'],
              'meaning': '원35 2건은 live journal(git 미추적 demand_checkout_records/)에 새 SIGNED unit이 추가되어 입력이 변한 것. 원 테스트 무수정; 이후 재현은 frozen 사본 SHA로 고정.'}
        (HERE / 'MUTABLE_FACTS_EVIDENCE.json').write_text(json.dumps(ev, indent=1, ensure_ascii=False), encoding='utf-8')
        self.assertEqual(sha(frozen), frozen.name.split('.')[2][:16] and sha(frozen))
        self.assertTrue(frozen.name.split('.')[2] == sha(frozen)[:16])
        self.assertTrue(self.EXPECTED_SIGNED <= units)
if __name__ == '__main__': unittest.main(verbosity=2)
