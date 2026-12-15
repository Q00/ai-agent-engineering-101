from pathlib import Path
S = Path(__file__).resolve().parents[1]
T = Path(__file__).resolve().parent


def rep(s, a, b):
    assert s.count(a) == 1, (a, s.count(a))
    return s.replace(a, b)


p = S / 'scope_amendment_guard.py'
s = p.read_text(encoding='utf-8')
a = '    """create trigger amend_outcome_signed before insert on amend_outcomes'
s = rep(s, a, """    # PENDING: no official market-AI decision writer is integrated, so even a direct DB writer cannot plant an
    # 'official' decision. A future parent-accepted migration must replace this with the owned consumer's binding.
    f\"\"\"create trigger market_decisions_official_pending before insert on market_decisions
        when new.provenance != '{FIXTURE}'
        begin select raise(abort, 'official market-AI decision writer not integrated (PENDING)'); end\"\"\",
""" + a)
p.write_text(s, encoding='utf-8')

p = S / 'test_scope_amendment.py'
s = p.read_text(encoding='utf-8')
a = "\n\nclass MigrationOnRealLedgerCopy(unittest.TestCase):"
s = rep(s, a, "\n" + (T / 'new_amend_tests.py').read_text(encoding='utf-8') + "\nclass MigrationOnRealLedgerCopy(unittest.TestCase):")
p.write_text(s, encoding='utf-8')

p = S / 'test_scope_routing.py'
s = p.read_text(encoding='utf-8')
s = rep(s, "        self.assertIsNone(self.gate(u=unit(grade=None)))                    # grade not stated: no grade check\n",
        "        # CORRECTION (brief item 2, stricter): the unit's grade must always be known, even if not stated\n"
        "        self.assertEqual(self.gate(u=unit(grade=None)), 'unit_grade_unknown')\n")
s = rep(s, "\n\nclass Readiness(unittest.TestCase):", '''

class QuoteGateCorrection(unittest.TestCase):
    """Brief item 2: explicit conditions are never dropped; only official kinds; unit grade always known."""

    def gate(self, d=None, u=None):
        return sr.quote_gate(d or dm(), u or unit(), 1000, 'q1', int(NOW) + 100, 50, NOW)

    def test_explicit_life_on_goods_without_expiry_holds(self):
        self.assertEqual(self.gate(d=dm(min_life_s=3600)), 'remaining_life_unverifiable')
        self.assertEqual(self.gate(d=dm(min_life_s=3600), u=unit(expires_at='soon')), 'remaining_life_unverifiable')
        self.assertEqual(self.gate(d=dm(min_life_s=3600), u=unit(expires_at=NOW - 1)), 'remaining_life_unverifiable')
        self.assertEqual(self.gate(d=dm(min_life_s=3600), u=unit(expires_at=NOW + 100)), 'remaining_life_short')
        self.assertIsNone(self.gate(d=dm(min_life_s=3600), u=unit(expires_at=NOW + 3600)))   # verifiable: seam ok
        self.assertIsNone(self.gate())                     # no explicit life: goods without expiry not refused

    def test_only_official_kinds(self):
        for k in ('invented', '', None, 'Goods', 'service', 1):
            self.assertEqual(self.gate(u=unit(kind=k)), 'kind_unknown', k)
        self.assertEqual(self.gate(u=unit(kind='food', expires_at=None)), 'expiry_malformed_or_expired')

    def test_unit_grade_always_known(self):
        for g in (None, '', 3):
            self.assertEqual(self.gate(u=unit(grade=g)), 'unit_grade_unknown', g)
            self.assertEqual(self.gate(d=dm(grade='A'), u=unit(grade=g)), 'grade_unconfirmed', g)
        self.assertIsNone(self.gate(u=unit(grade='C')))        # customer grade unspecified: any known grade ok


class Readiness(unittest.TestCase):''')
p.write_text(s, encoding='utf-8')
print('ok')
