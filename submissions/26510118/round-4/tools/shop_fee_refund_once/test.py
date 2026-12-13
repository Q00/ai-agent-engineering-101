def test(run,kit):
 g=run.__globals__
 assert g['AMOUNT']==347850-344162 and g['ORDER']=='o-a55d4a1d30f0' and g['TO']=='0x3d4cb31495b354fbc51eb7523f08443b091c9606'
 assert run({'op':'pay','order':g['ORDER'],'amount':1},kit)['error']=='bad_args'
 assert run({'op':'pay','order':'o-000000000000','amount':g['AMOUNT']},kit)['error']=='bad_args'
 assert run({'op':'pay','order':g['ORDER'],'amount':g['AMOUNT'],'to':'0x0'},kit)['error']=='bad_args'
 class T:testing=True
 assert run({'op':'pay','order':g['ORDER'],'amount':g['AMOUNT']},T())['error']=='writes_disabled_in_test'
 return True
