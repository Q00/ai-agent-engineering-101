def test(run, kit):
    r=run({}, kit)
    assert isinstance(r, dict)
    assert any('playbook' in k for k in r)
