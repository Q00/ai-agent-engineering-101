def test(run, kit):
    out = run({}, kit)
    assert out['ok'] is True
    assert isinstance(out['entries'], list)
    assert out['count'] == 0
