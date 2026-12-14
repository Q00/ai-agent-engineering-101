def test(run,kit):
 r=run({'op':'quote','sku':'G0026722f','qty':1},kit);assert r['ok']
 q=r['quote_id'];x=run({'op':'pay','quote_id':q,'approve_total_credits':1000,'reserve_credits':100000},kit);assert x['ok']
 assert run({'op':'pay','quote_id':q,'approve_total_credits':1000,'reserve_credits':100000},kit)['ok'] is False
