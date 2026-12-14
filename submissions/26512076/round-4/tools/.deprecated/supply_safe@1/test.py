import os
def test(run,kit):
 try:os.remove('supply_state.json')
 except FileNotFoundError:pass
 q=run({'op':'quote','sku':'test','qty':1},kit);assert q['ok'],q
 i=q['quote_id']
 assert not run({'op':'pay','quote_id':i,'approve_total_credits':999,'reserve_credits':100000},kit)['ok']
 x=run({'op':'pay','quote_id':i,'approve_total_credits':1000,'reserve_credits':100000},kit);assert x['ok'],x
 assert not run({'op':'pay','quote_id':i,'approve_total_credits':1000,'reserve_credits':100000},kit)['ok']
 x=run({'op':'confirm','quote_id':i},kit);assert x['ok'],x
 assert run({'op':'status','quote_id':i},kit)['record']['state']=='confirmed'
