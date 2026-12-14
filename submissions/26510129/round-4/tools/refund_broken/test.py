def test(run,kit):
 p=run.__globals__['parse_refunds']; d=run.__globals__['decide']
 assert p(' [{"order":"a"}] [{"order":"b"}] ') == [{'order':'a'},{'order':'b'}]
 assert p('')==[]
 try: p('[1]'); assert False
 except ValueError: pass
 o='o-test'; s={'order':o,'shop':'https://ours','warranty_hours':72}; b={'order':o,'hours_after_sale':4}
 assert d(o,s,b,{'https://ours'},[])[0]
 assert not d(o,s,b,{'https://other'},[])[0]
 assert not d(o,dict(s,warranty_hours=24),dict(b,hours_after_sale=30),{'https://ours'},[])[0]
 assert not d(o,s,b,{'https://ours'},[{'order':o}])[0]
 assert not d(o,s,None,{'https://ours'},[])[0]
