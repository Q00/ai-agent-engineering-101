from logic import planning

def test(run,kit):
    assert callable(planning)
    assert run({},kit)=={'supported':'restock window planning'}
