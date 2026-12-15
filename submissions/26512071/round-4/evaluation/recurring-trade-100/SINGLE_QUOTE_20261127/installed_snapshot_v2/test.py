def test(run,kit):
    import logic
    assert logic.EXPECTED=='bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'
    assert logic.OLD.count("deadline=min(float(expiry),now+120)")==1
    assert logic.NEW.startswith("if type(rawexp)")
    assert logic.M=='recurring-procurement-100-v1'
    old=getattr(kit,'testing',False)
    try:
        kit.testing=True
        out=run({},kit)
        assert out=={'ok':True,'state':'TEST_ONLY','side_effects':[]}
    finally: kit.testing=old
