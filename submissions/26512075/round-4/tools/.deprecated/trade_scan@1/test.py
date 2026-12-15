def test(run,kit):
    for n in (0,3001,True):
        try: run({'limit':n},kit); assert False
        except ValueError: pass