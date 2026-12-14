def test(run, kit):
    class K: pass
    out = run({'url': 'https://invalid.example/x'}, kit)
    assert 'error' in out
