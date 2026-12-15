def test(run,kit):
 r=run({'request_id':'t','order_id':'o','recipient':'0xb','amount_credits':1},kit)
 assert isinstance(r,dict) and 'status' in r
