def test(run, kit):
    result = run({}, kit)
    assert result['lines'] >= 109 and not result['errors'], result['errors']
    print({key: result[key] for key in ('lines', 'live', 'candidate')})
