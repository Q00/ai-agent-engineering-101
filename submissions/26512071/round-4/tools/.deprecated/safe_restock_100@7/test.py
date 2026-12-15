def test(run,kit):
    old=getattr(kit,'testing',False)
    try:
        kit.testing=True
        out=run({},kit)
        assert out=={'ok':True,'state':'TEST_ONLY','side_effects':[]}
    finally: kit.testing=old
