import json,httpx,importlib.util,base64
from pathlib import Path
def run(args,kit):
 inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json();old=httpx.get
 class R:
  def raise_for_status(self):pass
  def json(self):return inv
 class K:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,r):return 'stub'
  def sign_jwt(self,p,r):return 'stub.'+base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=')+'.stub'
 s=importlib.util.spec_from_file_location('cand','test_handler_choice_logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);httpx.get=lambda *a,**k:R()
 cases=[('총각김치 말고 배추김치 2kg 결제서 부탁해요','Gee21123c'),('배추김치 제외하고 총각김치 2kg 결제서 부탁해요','G02f9f99c'),('배추김치 말고 배추김치 결제서 부탁해요',None),('총각김치 말고 배추김치 2kg 결제서 보내지 마세요',None),('총각김치 제외 배추김치 제외 결제서 부탁해요',None),('총각김치 말고 배추김치 A등급 12시간 이상 결제서 부탁해요','Gee21123c'),('총각김치 말고 배추김치 B등급 결제서 부탁해요',None)]
 out=[]
 try:
  for text,want in cases:
   Path('test_checkout_locks.json').write_text('{}');r=m.run({'text':text,'task_id':'test'},K());jwt=(r.get('data') or {}).get('checkout_jwt');payload=json.loads(base64.urlsafe_b64decode(jwt.split('.')[1]+'===')) if jwt else None;got=payload.get('item') if payload else None;out.append({'text':text,'expected':want,'got':got,'reply':r.get('reply')})
 finally:httpx.get=old
 return {'results':out,'passed':all(x['expected']==x['got'] for x in out)}
