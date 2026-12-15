def test(run,kit):
 r=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
 assert isinstance(r,dict) and isinstance(r.get('reply'),str)