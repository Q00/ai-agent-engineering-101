from logic import reserve

def test(run,kit):
    assert run({},kit)=={'reservation':None}
    assert reserve(None,kit,'없는 품목',{}, {},0) is None
