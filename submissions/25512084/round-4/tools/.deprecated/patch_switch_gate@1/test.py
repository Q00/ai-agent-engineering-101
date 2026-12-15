def test(run, kit):
    S = "def answer(args,kit,core):\n    got=None\n    if not got:\n        brief=core.stock_brief(inv,cn,now)\n"
    r = run({'mode': 'dry_run', '_src': S}, kit)
    assert r.get('ok') is True, r
    assert r.get('dry_run') is True, r
    assert 'GATE1' in r.get('preview', ''), r
    r2 = run({'mode': 'dry_run', '_src': 'nothing here'}, kit)
    assert r2.get('ok') is False, r2
    r3 = run({'mode': 'dry_run', '_src': r['preview'] + 'x'}, kit)
    assert isinstance(r3, dict), r3
