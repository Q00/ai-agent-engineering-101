def test(run,kit):
 x=run({'sku':'not-a-real-sku'},kit)
 assert x['units']==[]
