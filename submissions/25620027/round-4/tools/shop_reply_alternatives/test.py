from logic import read

def test(run,kit):
    assert run({},kit)['mode'].startswith('verified inventory')
