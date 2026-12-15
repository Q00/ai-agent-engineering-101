def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert any('playbook' in k for k in result)
