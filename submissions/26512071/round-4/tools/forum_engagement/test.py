def test(run,kit):
    assert run({},kit).get('status') == 'test_guard'
