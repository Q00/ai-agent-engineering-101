import json,time,base64,importlib.util
from pathlib import Path
def run(args,kit):
 path='tools/customer_handler/logic.py' if args.get('live') else 'test_handler_choice_logic.py'
 s=importlib.util.spec_from_file_location('replay',path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 class K:
  testing=True;name='test';shop_url='https://example.test';market='https://example.test'
  def sign_jwt(self,p,r):return 'x.'+base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=')+'.x'
 out=[]
 for text,g,want in [('C등급 말고','C',False),('C등급 말고','B',True),('not C','C',False),('A 또는 B등급','C',False),('A 또는 B등급','B',True)]:
  u={'unit':'testunit','sku':'G12345678','name':'테스트 사과','grade':g,'cost':1000,'expires_at':time.time()+86400,'cert':{},'kind':'food'}
  for p,v in [('test_handler_inventory.json',{'units':[u]}),('test_prices.json',{}),('test_checkout_locks.json',{})]:Path(p).write_text(json.dumps(v))
  d=m.run({'text':f'G12345678 {text} 결제서 보내주세요','task_id':'test'},K());got=bool((d.get('data') or {}).get('checkout_jwt'));out.append({'condition':text,'grade':g,'want':want,'got':got,'reply':d.get('reply')})
 return {'cases':out,'failures':sum(x['want']!=x['got'] for x in out)}