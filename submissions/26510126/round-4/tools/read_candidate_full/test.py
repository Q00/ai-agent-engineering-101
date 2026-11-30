def test(run,kit):
 for part in ('logic','test'):
  r=run({'part':part,'limit':10},kit); assert r['length']>10 and len(r['text'])==10
