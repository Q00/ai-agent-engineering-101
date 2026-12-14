def test(run, kit):
 r=run({'items':[{'date':'2026-11-29','topic':'test','instruction':'ok'}]},kit)
 assert r['ok'] and isinstance(r['content'],list) and r['content'][0]['topic']=='test'
