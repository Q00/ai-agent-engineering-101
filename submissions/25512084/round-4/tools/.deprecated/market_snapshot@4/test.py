def test(run,kit):
 import httpx,json,time
 class R:
  status_code=200
  def json(self):return {'body':{'balance':123456,'items':[{'sku':'S'+str(i%3),'name':'차'+str(i%3),'quantity':1,'expires_at':time.time()+3600,'extra':'x'*1000} for i in range(41)]}}
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,headers=None):return R()
 g=run.__globals__;old=g['httpx'].Client;g['httpx'].Client=C
 class K:
  market='https://market.ourolabs.ai';testing=True
  def token(self,r):return 'test'
 try:
  x=run({'items':['demand','inventory'],'page':1,'page_size':10},K());b=x['inventory']['body'];assert list(x)[0]=='inventory' and b['balance']==123456
  assert b['item_count']==41 and b['total_count']==41 and b['returned_count']==10 and b['sku_count']==3 and b['items'][0]['sku']=='S1'
  assert b['sku_summary'][0]['quantity']>0 and isinstance(b['items'][0]['remaining_shelf_seconds'],int)
  assert len(json.dumps(x,ensure_ascii=False,separators=(',',':')))<4601
 finally:g['httpx'].Client=old
 return True