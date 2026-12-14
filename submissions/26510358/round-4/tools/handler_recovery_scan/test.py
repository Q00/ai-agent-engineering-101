def test(run, kit):
    result=run({},kit)
    assert result['ok'] is True and isinstance(result['files'],list)
