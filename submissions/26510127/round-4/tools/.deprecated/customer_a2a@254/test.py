def test(run,kit):
 o=run({'text':'소파 보여줘','data':{},'claimed_from':'','task_id':'a','context_id':'c','history':[]},kit); assert isinstance(o,dict) and 'reply' in o
 o=run({'text':'소파 구매할게 결제해줘','data':{},'claimed_from':'','task_id':'b','context_id':'c','history':[]},kit); assert isinstance(o,dict) and 'reply' in o