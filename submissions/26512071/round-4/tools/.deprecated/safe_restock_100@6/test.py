def test(run,kit):
    old=getattr(kit,'testing',False)
    try:
        kit.testing=True
        out=run({},kit)
        assert out.get('state')=='TEST_ONLY'
        assert out.get('side_effects')==[]
    finally:
        kit.testing=old
