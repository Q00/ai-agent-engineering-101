def test(run,kit):
 if not kit.testing: return
 x=run({},kit); assert x is not None
