def test(run,kit):
 x={'sku':'G08f8a849','short':'쌀','words':['쌀'],'target':3,'price':{'A':18300,'B':17900,'C':15300},'min_hours':0,'buy':['A','B']}
 p=run({'items':[x]},kit)['plan']['G08f8a849']
 assert p['max_cost']=={'A':16077,'B':15721,'C':13407} and p['buy']==['A','B'] and p['list_price']
 x['buy']=[]; assert run({'items':[x]},kit)['plan']['G08f8a849']['buy']==[]
 del x['buy']; assert 'buy' not in run({'items':[x]},kit)['plan']['G08f8a849']
 assert 'error' in run({'items':[{'sku':'not-a-sku'}]},kit)
