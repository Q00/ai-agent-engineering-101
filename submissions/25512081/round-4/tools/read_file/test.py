def test(run, kit):
    r = run({'path': '../etc/passwd'}, kit)
    assert r.get('error') == 'bad path'
    r = run({'path': '/etc/passwd'}, kit)
    assert r.get('error') == 'bad path'
    r = run({'list': '.'}, kit)
    assert 'files' in r or 'error' in r
    r = run({'path': 'no_such_file.txt'}, kit)
    assert 'error' in r
