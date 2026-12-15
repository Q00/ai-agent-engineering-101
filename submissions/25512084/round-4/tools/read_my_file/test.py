def test(run,kit):
    r=run({'path':'logic.py','length':50},kit)
    assert 'error' in r or 'content' in r
    assert 'error' in run({'path':'../etc/passwd'},kit)
    assert 'error' in run({'path':'data/../logic.py'},kit)
