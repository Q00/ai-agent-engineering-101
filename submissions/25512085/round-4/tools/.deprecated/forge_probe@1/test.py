def test(run, kit):
    result = run({}, kit)
    assert result == {'run_reached': True}
    return {'test_reached': True, **result}
