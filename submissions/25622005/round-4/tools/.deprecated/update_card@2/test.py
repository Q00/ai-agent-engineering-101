def test(run,kit):
 r=run({'items':[{'sku':'Gx','item':'생수','grade':'B','price':4280}]},kit)
 assert r['ok'] and r['card']['products'][0]['price']==4280
