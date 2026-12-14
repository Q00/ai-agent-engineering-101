from logic import run as status
def test(run,kit):
    assert 'candidate and ordinary checkout' in status({},kit)['mode']
