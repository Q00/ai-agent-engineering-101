def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r['ok'] and ('unsigned_counts' in r.get('checks',[]) or r.get('already_applied'))
