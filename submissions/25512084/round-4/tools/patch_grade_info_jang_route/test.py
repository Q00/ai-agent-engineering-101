def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r.get('ok') is True
    assert r.get('applied') is False
