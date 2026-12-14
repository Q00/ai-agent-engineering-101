def test(run,kit):
 rows=[{'customer':'늦은손님','sku':'A','name':'쌀','quote_id':'q1','asked_other_stock':True,'created_at':1}, {'customer':'답한손님','quote_id':'q2','asked_other_stock':True,'replied':True,'created_at':0}, {'customer':'일반손님','quote_id':'q3','asked_other_stock':False,'created_at':2}, {'customer':'오래된손님','quote_id':'q4','asked_other_stock':True,'created_at':0}]
 x=run({'op':'list_unanswered_quote_followups','conversations':rows},kit)['items']
 assert len(x)==2 and x[0]['customer']=='오래된손님'
 assert run({'op':'list_unanswered_quote_followups','conversations':[]},kit)['items']==[]
