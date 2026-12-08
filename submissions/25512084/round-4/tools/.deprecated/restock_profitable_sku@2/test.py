def test(run,kit):
 import httpx,time
 class R:
  def __init__(self,s,d): self.status_code=s; self.d=d; self.text='mock'
  def json(self): return self.d
 oldg,oldp=httpx.get,httpx.post
 try:
  kit.market='https://market.ourolabs.ai'; kit.token=lambda role:'token'; calls=[]; kit.pay=lambda *a,**k: calls.append(a) or '0xtest'
  httpx.get=lambda *a,**k:R(200,{'open':True})
  def scenario(exp,total=3000,grade='B'):
   def post(url,**kw):
    if 'quote' in kw['json']: return R(200,{'ok':True})
    return R(402,{'quote':'q','total':total,'pay':{'to':'x','wei':'1','data':'0x'},'units':[{'sku':'G1','grade':grade,'expires_at':exp}]})
   httpx.post=post
  scenario(None); out=run({'sku':'G1','sale_price':4000,'grade':'B'},kit); assert out['ok'] and out['remaining_hours'] is None
  scenario(time.time()+3600); assert run({'sku':'G1','sale_price':4000},kit)['reason']=='shelf_life_too_short'
  assert run({'sku':'G1','sale_price':3500,'min_profit':100,'min_shelf_hours':0.5},kit)['ok']
  scenario(None,3400); assert run({'sku':'G1','sale_price':3500,'min_profit':0},kit)['reason']=='not_profitable'
  assert run({'sku':'G1','sale_price':5000,'grade':'A'},kit)['reason']=='grade_mismatch'
 finally: httpx.get,httpx.post=oldg,oldp
