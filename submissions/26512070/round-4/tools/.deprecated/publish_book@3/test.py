def test(run,kit):
 b=run.__globals__['build']({'people':{'가-a':{'events':[{'observed_at':1,'observation':{'lives_in':'동네','thinking':'비밀'}}]}}},2,[(5,3,'가-a','공개 글'),(6,3,'가-b','다른 사람')])
 v=b['villagers'][0]
 assert v['home']=='동네' and '비밀' not in str(b)
 assert len(v['chapters'])==1 and v['chapters'][0]['evidence']['forum_id']==5
 assert v['affinity']==0 and v['history']==[]
 assert run({},kit)['villagers']>=0