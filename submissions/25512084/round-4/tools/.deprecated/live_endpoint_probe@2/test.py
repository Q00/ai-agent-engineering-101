def test(run,kit):
    r=run({'path':'/nonexistent-probe'}, kit)
    assert isinstance(r, dict)
    return True
