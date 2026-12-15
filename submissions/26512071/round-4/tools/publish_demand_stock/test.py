def test(run, kit):
    result = run({}, kit)
    assert result['ok'] is False
    assert result['status'] == 'FAIL_CLOSED'
