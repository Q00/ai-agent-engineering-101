def test(run, kit):
    result = run({}, kit)
    assert result['ok'] == True
    assert 'balance_wei' in result
    assert isinstance(result['balance_wei'], int)
    return True
