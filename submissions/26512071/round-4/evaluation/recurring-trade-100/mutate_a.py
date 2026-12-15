"""Mutation proof: each guard check removed in memory must make at least one test fail (negatives are meaningful)."""
import io
from pathlib import Path
import sys
import types
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = (ROOT / 'recurring_trade_guard.py').read_text(encoding='utf-8')
MUTANTS = {
    'no_prior_unit_settled_check': ('            if same:\n', '            if False:\n'),
    'cap_ignores_new_intent': ('spent + t.total_wei > CAP_WEI', 'spent > CAP_WEI'),
    'unknown_does_not_hold': ("if any(r[9] != 'confirmed' for r in rows):", 'if False:'),
    'no_nonce_replay_check': ("if con.execute('select 1 from intents where address", "if False and con.execute('select 1 from intents where address"),
    'no_review_window_check': ('if any(r[7] == slot', 'if False and any(r[7] == slot'),
    'trusted_test_cap_can_sign': ("if c.get('trusted_test') or req.get('testing'):", "if req.get('testing'):"),
    'admitted_preintent_tamper_ignored': ('if files[r[1]].sha256 != r[6]:', 'if False:'),
    'any_sku_eligible': ('sku not in ELIGIBLE_SKUS', 'False'),
    'logic_sha_not_checked': ("if c.get('logic_sha256') not in approved:", 'if False:'),
    'quote_ttl_not_checked': ('p.quote_expires_at > p.quote_requested_at + QUOTE_TTL or ', ''),
}
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT.parents[2] / 'scripts/round4')]
results = {}
for name, (old, new) in MUTANTS.items():
    assert SRC.count(old) == 1, name
    mod = types.ModuleType('recurring_trade_guard')
    mod.__file__ = str(ROOT / 'recurring_trade_guard.py')
    sys.modules['recurring_trade_guard'] = mod
    exec(compile(SRC.replace(old, new), mod.__file__, 'exec'), mod.__dict__)
    sys.modules.pop('test_recurring_trade_guard', None)
    import test_recurring_trade_guard as t
    suite = unittest.TestLoader().loadTestsFromModule(t)
    suite = unittest.TestSuite(x for x in suite if 'two_os_processes' not in str(x))   # subprocess imports real module
    r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    killed = [str(c[0]).split()[0] for c in r.failures + r.errors]
    results[name] = killed
    print(name, 'KILLED' if killed else 'SURVIVED', killed[:4])
sys.exit(0 if all(results.values()) else 1)
