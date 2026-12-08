def test(run,kit):
 import time,httpx
 old=httpx.post
 class R:
  status_code=200
  def json(self):return {'ok':True}
 try:
  httpx.post=lambda *a,**k:R();kit.token=lambda role:'x';calls=[];kit.pay=lambda *a,**k:calls.append(a) or '0xtest'
  u={'sku':'G','grade':'B','expires_at':None,'supplied_at':time.time()};q={'units':[u],'total':3000,'quote':'q','pay':{'to':'0x1','wei':str(3000*10**15),'data':'0x'}};a={'quote_data':q,'sku':'G','grade':'B','sale_price':5000}
  assert run(a,kit)['ok'] and len(calls)==1
  a['grade']='A';assert not run(a,kit)['ok'] and len(calls)==1
  a['grade']='B';u['expires_at']=time.time()+100;assert not run(a,kit)['ok'] and len(calls)==1
  u['expires_at']=None;q['pay']['wei']='1';assert not run(a,kit)['ok'] and len(calls)==1
 finally:httpx.post=old
