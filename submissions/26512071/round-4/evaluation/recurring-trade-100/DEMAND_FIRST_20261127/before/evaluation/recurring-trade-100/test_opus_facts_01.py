"""OPUS-FACTS-01: verified historical sales reach status/_compact/prompt as PAST facts only, separate from the
new100-cycle prior_sale_order/prior_settlement semantics; plus a real subprocess child_env regression."""
import importlib.util, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import recurring_trade_guard as rg
import recurring_trade_runtime as rt

FLAGS = ('sealed_commitment_verified', 'journal_binding_verified', 'checkout_hash_verified')


def rec(order, sku, amount, seq, **flags):
    r = {'seq': seq, 'order': order, 'sku': sku, 'unit': 'u-' + order[2:], 'grade': 'A', 'amount': amount}
    r.update({f: flags.get(f, True) for f in FLAGS})
    return r


class Facts(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        (self.root / rt.STAGE).mkdir(parents=True)

    def write(self, rows):
        (self.root / rt.SOLD[0]).write_text(json.dumps(rows), encoding='utf-8')

    def test_real_verified_file_has_exact_two_records_with_three_true_flags(self):
        rows = json.loads((HERE / 'VERIFIED_SOLD_UNITS.json').read_text(encoding='utf-8'))
        self.assertEqual(sorted(r['amount'] for r in rows), [8019, 11364])
        for r in rows:
            self.assertTrue(all(r[f] is True for f in FLAGS))
        shutil.copy(HERE / 'VERIFIED_SOLD_UNITS.json', self.root / rt.SOLD[0])
        self.assertEqual(rt.historical_sales(self.root), [['Gfb75cab6', 'A', 8019], ['Gee21123c', 'A', 11364]])

    def test_unproven_records_are_excluded(self):
        good = rec('o-aaaaaa01', 'Gfb75cab6', 8019, 2)
        bad = [rec('o-bbbbbb0%d' % i, 'Gee21123c', 99999, 3, **{f: False}) for i, f in enumerate(FLAGS)]
        bad += [dict(rec('o-cccccc01', 'Gee21123c', 77777, 4), checkout_hash_verified='true'),
                {k: v for k, v in rec('o-dddddd01', 'Gee21123c', 66666, 5).items() if k != 'journal_binding_verified'},
                rec('o-eeeeee01', 'Gee21123c', '55555', 6)]
        self.write([good] + bad + [good])                                            # duplicate collapses
        self.assertEqual(rt.historical_sales(self.root), [['Gfb75cab6', 'A', 8019]])

    def test_history_never_becomes_cycle_proof_or_prior_settlement(self):
        shutil.copy(HERE / 'VERIFIED_SOLD_UNITS.json', self.root / rt.SOLD[0])
        rg.RecurringLedger(self.root).initialize()
        st = rt.status(self.root)
        self.assertEqual(len(st['historical_sales']), 2)
        for sku in rg.ELIGIBLE_SKUS_ORDERED:
            self.assertEqual(st['skus'][sku]['next_cycle'], 1)
            self.assertIsNone(st['skus'][sku]['prior_sale_order'])
            self.assertFalse(rt.unit_settled(self.root, sku, sku + '.c1', None))
        for o in ('o-078658921177', 'o-ab31159149dd'):                            # historical order != cycle proof
            self.assertFalse(rt.unit_settled(self.root, 'Gfb75cab6', 'Gfb75cab6.c1', o))
        c = rt._compact(st)
        self.assertEqual(c['historical_verified_sales[sku,grade,amount]'], st['historical_sales'])
        self.assertTrue(all(v[2] is None for v in c['sku:[next_cycle,last_state,prior_sale_order]'].values()))

    def test_prompt_labels_history_and_fits_1500_under_long_facts(self):
        facts = {'activated': True, 'gas_reserve_credits': 3, 'remaining_wei': str(10 ** 20), 'unresolved': ['x'] * 99,
                 'skus': {s: {'next_cycle': 97, 'last_state': 'SETTLED', 'prior_sale_order': 'o-' + 'f' * 40,
                              'extra': 'x' * 900} for s in rg.ELIGIBLE_SKUS_ORDERED},
                 'historical_sales': [['G' + 'f' * 15, 'AAAA', 10 ** 12]] * 50, 'noise': 'y' * 5000}
        text = rt.prompt(facts)
        self.assertLessEqual(len(text), 1500)
        for label in ('safe_restock_100', 'execute=true', 'mandate_id=recurring-procurement-100-v1', 'max_tokrw=100',
                      'go=true', 'qty=1', 'expected_resale_credits', 'gas_reserve_credits=3', 'prior_settlement',
                      'Never retry', 'o-' + 'f' * 40, 'historical_verified_sales', 'NOT guaranteed future prices',
                      'NOT prior_settlement or cycle eligibility', 'fresh official authenticated inventory/quote',
                      'declining is valid', *rg.ELIGIBLE_SKUS_ORDERED):
            self.assertIn(label, text)

    def test_real_status_prompt_contains_exact_history(self):
        text = rt.prompt(rt.status(ROOT))
        self.assertLessEqual(len(text), 1500)
        self.assertIn('["Gfb75cab6","A",8019]', text)
        self.assertIn('["Gee21123c","A",11364]', text)


class ChildEnvSubprocess(unittest.TestCase):
    def test_child_env_drops_infected_parent_pythonpath_in_real_subprocess(self):
        spec = importlib.util.spec_from_file_location('consumer_env', HERE / 'RECURRING_CONSUMER.py')
        c = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(c)
        with tempfile.TemporaryDirectory(dir=HERE) as d:
            (Path(d) / 'json.py').write_text('raise SystemExit(97)\n', encoding='utf-8')  # infected shadow module
            infected = dict(os.environ, PYTHONPATH=d)
            code = 'import json,os,sys;print(json.dumps([os.environ.get("PYTHONPATH"),sys.flags.no_user_site]))'
            bad = subprocess.run([sys.executable, '-c', code], env=infected, capture_output=True, text=True, timeout=60)
            self.assertEqual(bad.returncode, 97)                                      # contaminated baseline fails
            ok = subprocess.run([sys.executable, '-c', code], env=c.child_env(infected), capture_output=True,
                                text=True, timeout=60)
            self.assertEqual(ok.returncode, 0, ok.stderr[-300:])
            self.assertEqual(json.loads(ok.stdout), [None, 1])


if __name__ == '__main__':
    unittest.main()
