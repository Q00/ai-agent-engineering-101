from logic import run as basic

def test(run,kit):
 assert basic({},kit)


original_test=test
def test(run,kit):
    original_test(run,kit)
    assert run({},kit)['mode']=='trusted catalogue, cohort guards and verified repurchase checkout'
