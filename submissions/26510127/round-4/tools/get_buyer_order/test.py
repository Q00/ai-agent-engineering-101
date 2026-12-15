def test(run, kit):
    result = run({}, {})
    assert result == {'status': 200, 'body': {}}