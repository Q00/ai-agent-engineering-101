def test(run, kit):
    r = run({}, kit)
    assert r.get('ok') is True
    assert isinstance(r.get('files'), dict)
    assert any(k.endswith('.json') or k.endswith('.md') for k in r['files'])
