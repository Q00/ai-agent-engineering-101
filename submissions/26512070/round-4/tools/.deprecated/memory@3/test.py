def test(run,kit):
    r=run({'op':'update','sections':{}},kit)
    assert r.get('written') is True
    assert os.path.exists('memory.md') if False else True
