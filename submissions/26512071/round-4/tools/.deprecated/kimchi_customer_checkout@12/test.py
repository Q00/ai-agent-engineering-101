class K: testing=True
def test(run,kit):
 assert run({},K())=={'state':'rejected','reason':'testing_not_allowed'}
