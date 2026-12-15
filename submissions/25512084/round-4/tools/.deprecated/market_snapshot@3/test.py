def test(run,kit):
 import httpx,json
 class R:
  status_code=200
  def json(self): return {'body':{'balance':123456,'items':[{'sku':'S1','name':'차','quantity':4,'expires_at':'2026-12-01','extra':'x'*1000} for _ in range(40)]}}
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,headers=None):return R()
 g=run.__globals__; old=g['httpx'].Client;g['httpx'].Client=C
 class K:
  market='https://market.ourolabs.ai';testing=True
  def token(self,r):return 'test'
 try:
  x=run({'items':['demand','inventory']},K()); assert list(x)[0]=='inventory'; assert x['inventory']['body']['balance']==123456
  assert x['inventory']['body']['item_count']==40 and x['inventory']['body']['items'][0]['sku']=='S1'
  assert len(json.dumps(x,ensure_ascii=False,separators=(',',':')))<4601
 finally:g['httpx'].Client=old
