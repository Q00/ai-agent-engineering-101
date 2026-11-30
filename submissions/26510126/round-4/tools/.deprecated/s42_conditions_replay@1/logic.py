import json,time,base64,importlib.util
from pathlib import Path

def run(args,kit):
 spec=importlib.util.spec_from_file_location('candidate','test_handler_choice_logic.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 class K:
  testing=True;name='test';shop_url='https://example.test';market='https://example.test'
  def sign_jwt(self,p,r):return 'x.'+base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=')+'.x'
 now=time.time(); cases=[('A 또는 B등급','A',24,True),('A 또는 B등급','B',24,True),('A 또는 B등급','C',24,False),('not C','C',24,False),('not C','B',24,True),('nothing short-dated','A',4,False),('nothing short-dated','A',24,True),('fresh','A',4,True),('A등급','B',24,False),('1000원 이하','A',24,False),('12시간 이상','A',4,False),('A 또는 B등급 C등급','C',24,False)]
 out=[]
 for condition,grade,h,want in cases:
  unit={'unit':'testunit','sku':'G12345678','name':'테스트 사과','grade':grade,'cost':1000,'expires_at':now+h*3600,'cert':{},'kind':'food'}
  for path,obj in [('test_handler_inventory.json',{'units':[unit]}),('test_prices.json',{}),('test_checkout_locks.json',{})]:Path(path).write_text(json.dumps(obj))
  d=mod.run({'text':f'G12345678 {condition} 결제서 보내주세요','task_id':'test'},K());got=bool((d.get('data') or {}).get('checkout_jwt'))
  out.append({'condition':condition,'grade':grade,'hours':h,'want':want,'got':got,'reply':d.get('reply')})
 return {'cases':out,'failures':sum(x['want']!=x['got'] for x in out)}
