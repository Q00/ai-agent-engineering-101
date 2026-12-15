def test(run,kit):
 import json,time
 class R:
  status_code=200
  def json(self):return {'body':{'balance':123456,'items':[{'sku':'S'+str(i%3),'name':'동서 둥굴레차'*13,'unit':'u-'+str(i),'quantity':1,'grade':'C','expires_at':time.time()+3600,'cost':1234} for i in range(41)]}}
 class C:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,headers=None):return R()
 class K:
  market='https://market.ourolabs.ai'
  def token(self,r):assert r=='shop';return 'test'
 m=run.__globals__['httpx'];old=m.Client;m.Client=C
 try:
  seen=[];off=0
  while off is not None:
   x=run({'items':['inventory'],'page_size':30,'offset':off},K());b=x['inventory']['body'];assert b['total_count']==41 and b['balance']==123456 and b['returned_count']>0 and len(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode())<=4500
   seen.extend(row['unit'] for row in b['items']);off=b['next_offset'];assert off is None or off==len(seen)
  assert seen==['u-'+str(i) for i in range(41)]
  b=run({'items':['inventory'],'sku':'s1','offset':13},K())['inventory']['body'];assert b['matched_count']==14 and b['total_count']==41 and b['items'][0]['unit']=='u-40' and b['next_offset'] is None and b['items'][0]['remaining_shelf_seconds']>0
  b=run({'items':['inventory'],'page':1,'page_size':10},K())['inventory']['body'];assert b['items'][0]['unit']=='u-10'
 finally:m.Client=old
 return True