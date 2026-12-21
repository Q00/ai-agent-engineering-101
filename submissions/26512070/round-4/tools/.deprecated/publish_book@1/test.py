def test(run,kit):
 build=run.__globals__['build']
 b=build({'people':{'가':{'events':[{'observed_at':1,'observation':{'lives_in':'동네','thinking':'비밀'}}],'purchases':[{'seq':1}]}}},2)
 assert b['villagers'][0]['home']=='동네' and '비밀' not in str(b) and 'purchases' not in str(b)
 assert b['villagers'][0]['affinity']==0 and b['villagers'][0]['history']==[]
 assert run({},kit)['villagers']>=0