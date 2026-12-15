class K:
 testing=True
def test(run,kit):
 r=run({},K());assert r=={'state':'rejected','reason':'testing_not_allowed'}
