def test(run,kit):
    import logic
    assert logic.NEW.startswith('if type(rawexp)')
    assert 'rawexp=expiry' not in logic.NEW
    old=getattr(kit,'testing',False)
    try:
        kit.testing=True
        out=run({},kit)
        assert out=={'ok':True,'state':'TEST_ONLY','side_effects':[]}
    finally: kit.testing=old
