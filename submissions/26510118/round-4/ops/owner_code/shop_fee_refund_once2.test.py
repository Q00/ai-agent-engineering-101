def test(run,kit):
 g=run.__globals__;due=g['due']
 assert due('o-7a404a2eb6bb')==3675 and due('o-dcc07ebc4419')==1176
 for o,d in g['DUE'].items():assert d['price']-d['refunded']==d['price']//100+210,o
 assert run({'op':'pay','order':'o-7a404a2eb6bb','amount':1},kit)['error']=='bad_args'
 assert run({'op':'pay','order':'o-000000000000','amount':3675},kit)['error']=='bad_args'
 assert run({'op':'pay','order':'o-dcc07ebc4419','amount':1176,'to':'0x0'},kit)['error']=='bad_args'
 class T:testing=True
 assert run({'op':'pay','order':'o-7a404a2eb6bb','amount':3675},T())['error']=='writes_disabled_in_test'
 assert run({'op':'pay','order':'o-dcc07ebc4419','amount':1176},T())['error']=='writes_disabled_in_test'
 return True
