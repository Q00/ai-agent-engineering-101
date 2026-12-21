def test(run,kit):
    r=run({'op':'update','sections':{}},kit)
    assert r.get('written') is True
    assert run({'op':'archive_notes'},kit).get('testing') is True
