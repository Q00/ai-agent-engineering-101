def test(run,kit):
 r=run({'mode':'dry_run'},kit)
 assert r['ok'] and all(r['checks'].values()) and not r['applied']
