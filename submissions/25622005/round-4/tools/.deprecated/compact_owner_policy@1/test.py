def test(run, kit):
 r=run({'items':[{'date':'2026-11-29','topic':'test','instruction':'ok'}]},kit)
 assert r['ok'] and r['length']<1500
