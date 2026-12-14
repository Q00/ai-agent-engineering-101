def test(run, kit):
    # Test without args returns a dict with status and json
    result = run({}, type('Kit', (), {'testing': True, 'timeout': 10})())
    assert result.get('status') == 200, 'expected status 200 in test mode'
    assert isinstance(result.get('json'), dict), 'expected json dict'
    return True