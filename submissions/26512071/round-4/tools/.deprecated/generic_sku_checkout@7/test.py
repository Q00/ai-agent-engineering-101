def test(run, kit):
 import logic
 assert len(logic.RH)==64
 assert logic.RH.endswith('ee30f')
 class K:
  testing=True
 assert run({},K())=={'state':'rejected','reason':'testing_not_allowed'}
