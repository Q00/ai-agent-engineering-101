def test(run,kit):
 import httpx
 old=httpx.Client
 a={'seq':1,'prev':'0'*64,'hash':'a','round':4,'kind':'supply','data':{'shop':kit.name,'name':'쌀','total':12}}
 b={'seq':2,'prev':'a','hash':'b','round':4,'kind':'sale','data':{}}
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):pass
  def json(self):return self.v
 class C:
  def __init__(self,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,params):return R({0:[a],1:[b],2:[]}[params['after']])
 try:
  httpx.Client=C;x=run({},kit);assert x['ok'] and x['rows']==2 and len(x['supply'])==1 and x['supply'][0]['data']['name']=='쌀'
  b['prev']='bad';assert not run({},kit)['ok']
 finally:httpx.Client=old
