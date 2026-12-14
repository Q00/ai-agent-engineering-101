import os,json
def test(run,kit):
 try:os.remove('supply_state.json')
 except FileNotFoundError:pass
 def call(a):return json.loads(run(a,kit))
 assert not call({'op':'quote','sku':'a','qty':0})['ok']
 q=call({'op':'quote','sku':'a','qty':1});assert q['ok'] and q['quote_id']=='testquote'
 assert not call({'op':'pay','quote_id':'testquote','approve_total_credits':999,'reserve_credits':100000})['ok']
 p=call({'op':'pay','quote_id':'testquote','approve_total_credits':1000,'reserve_credits':100000});assert p['state']=='sent'
 assert not call({'op':'pay','quote_id':'testquote','approve_total_credits':1000,'reserve_credits':100000})['ok']
 assert call({'op':'status','quote_id':'testquote'})['record']['state']=='sent'
 assert call({'op':'confirm','quote_id':'testquote'})['state']=='confirmed'
 os.remove('supply_state.json')
