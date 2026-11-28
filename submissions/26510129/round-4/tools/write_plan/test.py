def test(run,kit):
 r=run({'items':[{'sku':'G08f8a849','short':'쌀','words':['쌀'],'target':3,'price':{'A':18300},'min_hours':0}]},kit)
 assert r['plan']['G08f8a849']['max_cost']['A']==16077
 assert r['plan']['G08f8a849']['list_price']
 assert 'error' in run({'items':[{'sku':'not-a-sku'}]},kit)
