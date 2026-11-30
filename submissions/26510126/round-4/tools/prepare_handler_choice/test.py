def test(run, kit):
    result = run({}, kit)
    assert result['ready'] and not result['changed'], result
