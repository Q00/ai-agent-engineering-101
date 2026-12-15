def test(run, kit):
    out=run({},kit)
    assert out.get('ok') is True
    assert 'items' in out
