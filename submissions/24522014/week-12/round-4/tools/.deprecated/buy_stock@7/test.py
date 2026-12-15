class Resp:
 def __init__(self,s,o): self.status_code=s; self.o=o
 def json(self): return self.o

def test(run,kit):
 class X:
  calls=[]; mode='ok'
  @staticmethod
  def post(*a,**k):
   X.calls.append(1)
   if len(X.calls)==1:
    u={'kind':'food','cost':100,'expires_at':2000000000}
    q={'quote':'q1','total':10,'units':[u],'pay':{'to':'0xWHOLE','wei':'1000','data':'0x'}}
    if X.mode=='bad': q['quote']={}
    if X.mode=='n': q['units']=[]
    if X.mode=='w': q['pay']['wei']='1001'
    return Resp(402,q)
   return Resp(200,{'settled':True})
  @staticmethod
  def get(*a,**k): return Resp(200,{'market_address':'0xWHOLE','credit_wei':100})
 old=run.__globals__['httpx']; run.__globals__['httpx']=X; oldpay=kit.pay; n=[0]; kit.pay=lambda *a,**k:n.__setitem__(0,n[0]+1) or 'tx'
 try:
  for m in ['bad','n','w']:
   X.calls=[]; X.mode=m; n[0]=0; assert 'blocked' in run({'sku':'a','qty':1},kit) and n[0]==0
  X.calls=[]; X.mode='ok'; n[0]=0; assert run({'sku':'a','qty':1},kit)['settled'] and n[0]==1
 finally: run.__globals__['httpx']=old; kit.pay=oldpay
