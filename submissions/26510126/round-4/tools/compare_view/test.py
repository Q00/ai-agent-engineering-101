def test(run, kit):
    assert isinstance(run({}, kit), list)
    for row in run({'missing': True}, kit):
        assert row['live']['ok'] is True
        assert not row['candidate'].get('payload')
