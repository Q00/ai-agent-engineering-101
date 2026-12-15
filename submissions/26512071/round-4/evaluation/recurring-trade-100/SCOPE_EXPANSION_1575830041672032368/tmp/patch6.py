from pathlib import Path
S = Path(__file__).resolve().parents[1]
def rep(s, a, b, n=1):
    assert s.count(a) == n, (a, s.count(a))
    return s.replace(a, b)
p = S / 'scope_amendment_guard.py'; s = p.read_text(encoding='utf-8')
sp = """        select raise(abort, 'global: review spacing < 1800 s since the last admission (either route) or clock regression')
            where {_too_close()};
"""
cap = """        select raise(abort, 'global: lifetime 100 tOKRW all-in exceeded') where {_exceeds('new.total_wei')};
"""
s = rep(s, sp, '', 2)
s = rep(s, cap, cap + sp, 2)
a = """            last = max([r[5] for r in old] + [r[9] for r in rows], default=None)
            if last is not None and now < last:
                raise GuardRejected('clock regression: now is before the last admission (either route); hold')
            if last is not None and now - last < rg.REVIEW_SECONDS:
                raise GuardRejected(f'review spacing {now - last:.0f} s < {rg.REVIEW_SECONDS} s since the last '
                                    'admission (either route)')
"""
s = rep(s, a, '')
b = """                raise GuardRejected('one purchase per review window already admitted (either route)')
"""
s = rep(s, b, b + a.replace('            ', '            ', 1))
p.write_text(s, encoding='utf-8')
p = S / 'test_scope_amendment.py'; s = p.read_text(encoding='utf-8')
s = rep(s, """                    None, 0, None)
            con.execute(f'insert into intents""", """                    None, self.clock() + rg.REVIEW_SECONDS, None)   # valid created (spacing trigger)
            con.execute(f'insert into intents""")
s = rep(s, """        self.assertEqual([i['route'] for i in self.g()['intents']], ['amendment', 'original'])""",
"""        self.assertEqual([i['route'] for i in sorted(self.g()['intents'], key=lambda i: i['created'])],
                         ['amendment', 'original'])""")
s = rep(s, """quote_id=r['quote_id'] + 'z',""", """quote_id=r['quote_id'] + 'z', cycle_seq=r['cycle_seq'] + 100,""")
p.write_text(s, encoding='utf-8'); print('ok')
