def test(run,kit):
 import httpx,time
 class R:
  def __init__(self,s,d): self.status_code=s; self.d=d; self.text='mock'
  def json(self): return self.d
 oldg,oldp=httpx.get,httpx.post
 try:
  kit.market='https://market.ourolabs.ai'; kit.token=lambda role:'token'; calls=[]; kit.pay=lambda *a,**k: calls.append(a) or '0xtest'
  kind=['food']; exp=[time.time()+100*3600]; total=[3000]
  httpx.get=lambda url,**kw:R(200,[{'sku':'G1','kind':kind[0]}] if url.endswith('/api/catalog') else {'open':True})
  def post(url,**kw):
   if 'quote' in kw['json']: return R(200,{'ok':True})
   return R(402,{'quote':'q','total':total[0],'pay':{'to':'x','wei':'1','data':'0x'},'units':[{'sku':'G1','grade':'B','expires_at':exp[0]}]})
  httpx.post=post
  out=run({'sku':'G1','sale_price':5000,'grade':'B'},kit); assert out['ok'] and out['net_estimate']==1200 and len(calls)==1
  assert run({'sku':'G1','sale_price':4000},kit)['reason']=='not_profitable' and len(calls)==1
  kind[0]='goods'; exp[0]=None
  out=run({'sku':'G1','sale_price':5000},kit); assert not out['ok'] and out['costs']['future_storage_48h_estimate']==720
  assert run({'sku':'G1','sale_price':6000,'grade':'A'},kit)['reason']=='grade_mismatch'
  kind[0]='food'; assert run({'sku':'G1','sale_price':6000},kit)['reason']=='missing_food_expiry'
  exp[0]=time.time()+3600; assert run({'sku':'G1','sale_price':6000},kit)['reason']=='shelf_life_too_short'
  assert len(calls)==1
 finally: httpx.get,httpx.post=oldg,oldp
