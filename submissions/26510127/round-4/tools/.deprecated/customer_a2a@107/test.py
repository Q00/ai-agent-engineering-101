def test(run,kit):
 assert kit.testing
 x=run({'text':'커튼 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
 assert isinstance(x,dict) and 'reply' in x
 y=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
 assert isinstance(y,dict) and 'reply' in y