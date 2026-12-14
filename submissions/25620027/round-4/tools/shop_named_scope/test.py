from logic import run as available
def test(run,kit):
    assert 'requires' in available({},kit)
