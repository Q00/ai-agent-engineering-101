import json,os
class Resp:
 def __init__(s,o):s.o=o
 def raise_for_status(s):pass
 def json(s):return s.o
class H:
 def __init__(s,o):s.o=o
 def get(s,*a,**k):return Resp(s.o)
class K:
 market='https://market.ourolabs.ai';name='온종일마트';shop_url='x';testing=True
 def token(s,r):return 't'
 def sign_jwt(s,p,r):s.n=getattr(s,'n',0)+1;return 'j'
def test(run,kit):
 with open('policy.json','w') as f:json.dump({'target_margin_pct':18,'min_margin_pct':6},f)
 old=run.__globals__['httpx'];run.__globals__['httpx']=H({'units':[{'sku':'A','grade':'A','cost':100,'category':'food'},{'sku':'B','grade':'B','cost':100,'category':'food'},{'sku':'C','grade':'C','cost':100,'category':'food'}],'catalog':[{'sku':'X','category':'food'},{'sku':'Y','category':'tool'}]});k=K()
 assert run({'data':{'sku':'A','min_grade':'B'}},k)['state']=='completed'
 assert run({'data':{'sku':'B','min_grade':'B'}},k)['state']=='completed'
 assert run({'data':{'sku':'C','min_grade':'B'}},k).get('data') is None
 assert run({'data':{'sku':'A','min_grade':'Z'}},k)['state']=='input_required'
 k.n=0;r=run({'data':{'sku':'X','min_grade':'B'}},k);assert r['state']=='input_required' and k.n==0 and 'Y' not in r['reply']
 run.__globals__['httpx']=old;os.remove('policy.json')