import json,time,httpx,importlib.util,base64
from pathlib import Path

def run(args,kit):
 inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json(); orig=httpx.get
 class R:
  def raise_for_status(self):pass
  def json(self):return inv
 class K:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,r):return 'stub'
  def sign_jwt(self,p,r):return 'stub.'+base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=')+'.stub'
 s=importlib.util.spec_from_file_location('cand','test_handler_choice_logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);httpx.get=lambda *a,**k:R()
 tests=[('G36ca7485 10000원 이하 상품 결제서 부탁합니다',True),('G36ca7485 1000원 이하 상품 결제서 부탁합니다',False),('G36ca7485 1000원 이상 상품 결제서 부탁합니다',True),('G36ca7485 10000원 이상 상품 결제서 부탁합니다',False),('G36ca7485 10000원 이하 결제서 보내지 마세요. 결제서 부탁합니다',False),('10000원 이하 결제서 부탁합니다',False)]
 out=[]
 try:
  for text,expected in tests:
   Path('test_checkout_locks.json').write_text('{}');r=m.run({'text':text,'task_id':'test'},K());has=bool((r.get('data') or {}).get('checkout_jwt'));out.append({'text':text,'expected':expected,'got':has,'reply':r.get('reply')})
 finally:httpx.get=orig
 return {'results':out,'passed':all(x['got']==x['expected'] for x in out)}
