def test(run,kit):
 r=run({'tokens':['__NOT_A_PRODUCT__']},kit); assert r['units']==[] and r['frozen_at']>0
