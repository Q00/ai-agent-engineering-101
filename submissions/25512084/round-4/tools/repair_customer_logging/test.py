import os
def test(run,kit):
 p='data/merchant_v59.py';os.makedirs('data',exist_ok=True);exists=os.path.exists(p);old=open(p,'rb').read() if exists else None
 try:
  src="import httpx,re,time,uuid,datetime\nBUY=re.compile('구매')\nCOND=re.compile('확인되면')\ndef f(q,u,p):\n return {'outcome':'checkout_issued','SKU':u['sku'],'price':p}\n"
  open(p,'w').write(src);assert run({},kit)['status']=='fixed';ns={};exec(open(p).read(),ns)
  assert ns['f']('가격 알려주세요',{'sku':'x'},1)['outcome']=='information_provided'
  assert ns['f']('구매',{'sku':'x'},1)['outcome']=='checkout_issued'
  assert ns['f']('확인되면 구매',{'sku':'x'},1)['outcome']=='information_provided'
  assert run({},kit)['status']=='already_fixed'
  open(p,'w').write('unexpected');assert not run({},kit)['ok']
 finally:
  if exists:open(p,'wb').write(old)
  elif os.path.exists(p):os.remove(p)
