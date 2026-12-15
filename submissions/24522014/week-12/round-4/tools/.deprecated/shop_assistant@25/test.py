import os,tempfile,time
def test(run,kit):
 import httpx
 cwd=os.getcwd();os.chdir(tempfile.mkdtemp())
 try:
  now=time.time()
  inv=[{'sku':'G1','name':'한계란 유정란 20구','cost':5501,'list_price':12900,'grade':'A','expires_at':now+86400*5,'supplied_at':now,'unit':'U1','kind':'food'},{'sku':'G2','name':'한계란 특란 40구','cost':11000,'list_price':25900,'grade':'A','expires_at':now+86400*3,'supplied_at':now,'unit':'U2','kind':'food'}]
  class R:
   def json(self):return {'units':inv}
  httpx.get=lambda *a,**k:R()
  pl=[]
  class K:
   name='kcwarni-mart';shop_url='https://example.invalid/'
   market='https://market.ourolabs.ai'
   def token(self,role):return 'x'
   def sign_jwt(self,p,role):
    pl.append(p);return 'JWT'
  kk=K()
  def go(text,who):
   return run({'text':text,'claimed_from':who,'task_id':who},kk)
  r=go('계란 20구 살게요','t1');assert 'checkout_jwt' in str(r.get('data',{})) and pl[-1]['item']=='G1',r
  r=go('계란 40구 살게요','t2');assert pl[-1]['item']=='G2',r
  r=go('결제서가 거절됐어요 계란 20구 다시 보내주세요','t3');assert not r.get('defer'),r
  r=go('송금했는데 못 받았어요','t4');assert r.get('defer'),r
  n=len(pl);r=go('계란 20구 100에 살게요','t5');assert len(pl)==n and 'checkout_jwt' not in str(r),r
 finally:
  os.chdir(cwd)
