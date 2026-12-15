from pathlib import Path
p = Path(__file__).resolve().parents[1] / 'test_scope_amendment.py'
s = p.read_text(encoding='utf-8')
def rep(a, b):
    global s
    assert s.count(a) == 1, (a, s.count(a))
    s = s.replace(a, b)
rep("""def write_amend(root, sku, seq, credits, now, cat, dem, obs=('handler_in:aaaa',), qid=None, prior=None,
                conditions=None, **over):""", """def write_amend(root, sku, seq, credits, now, cat, dem, obs=('handler_in:aaaa',), qid=None, prior=None,
                conditions=None, decision=None, **over):""")
rep("""             conditions=conditions or {'grade': None, 'max_credits': None, 'min_life_s': None})""",
"""             conditions=conditions or {'grade': None, 'max_credits': None, 'min_life_s': None},
             market_decision_id=decision and decision['id'], market_decision_sha256=decision and decision['sha256'])""")
rep("""    def buy_new(self, sku, seq, credits, wei=None, **kw):
        cat, dem = kw.pop('snap', None) or self.snaps()
        write_amend(self.root, sku, seq, credits, self.clock(), cat, dem, **kw)""",
"""    def decide(self, sku, cat, dem, obs=('handler_in:aaaa',), conditions=None, resale=3000, **over):
        \"\"\"FIXTURE market-AI decision record (provenance 'fixture'): stands in for the official consumer's output in
        seam tests only. Engineering never chooses the SKU; tests pass it explicitly.\"\"\"
        d = dict(schema=sa.DECISION_SCHEMA, amendment_id=sa.AMENDMENT_ID, review_event='fixture-review:1',
                 catalog_snapshot_id=cat['id'], catalog_snapshot_sha256=cat['sha256'], demand_snapshot_id=dem['id'],
                 demand_snapshot_sha256=dem['sha256'], obs=list(obs), sku=sku,
                 conditions=conditions or {'grade': None, 'max_credits': None, 'min_life_s': None},
                 resale_credits=resale)
        d.update(over)
        return self.amend.record_fixture_decision(d)

    def buy_new(self, sku, seq, credits, wei=None, **kw):
        \"\"\"Without snap=: fresh fixture snapshots + a fixture decision selecting exactly this purchase (if the
        decision itself cannot be recorded the preintent carries none and admission must refuse). With snap= and no
        decision=: NO decision is bound (the parent probe case).\"\"\"
        if 'snap' in kw:
            cat, dem = kw.pop('snap')
        else:
            cat, dem = self.snaps()
            if 'decision' not in kw:
                try:
                    kw['decision'] = self.decide(sku, cat, dem, kw.get('obs', ('handler_in:aaaa',)),
                                                 kw.get('conditions'))
                except sa.GuardRejected:
                    kw['decision'] = None
        write_amend(self.root, sku, seq, credits, self.clock(), cat, dem, **kw)""")
rep("""        cat, dem = self.snaps()
        write_amend(self.root, X, 1, credits, t_new, cat, dem)""", """        cat, dem = self.snaps()
        write_amend(self.root, X, 1, credits, t_new, cat, dem, decision=self.decide(X, cat, dem))""")
p.write_text(s, encoding='utf-8')
print('ok')
