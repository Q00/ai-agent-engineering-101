import importlib.util,sys,time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS

def load(path):
 p=Path(path).resolve();s=importlib.util.spec_from_file_location('parity_'+p.stem,p);m=importlib.util.module_from_spec(s);sys.modules[m.__name__]=m
 exec(compile(p.read_text(encoding='utf8'),str(p),'exec'),m.__dict__);return m

def exercise(handler,sku,expected):
 signed=[]
 def sign(p,r):
  signed.append((dict(p),r));return 'fixture.header.signature'
 fake=NS(name='fixture',shop_url='https://fixture.invalid',sign_jwt=sign)
 def call(text):return handler(dict(text=text,context_id='parity',task_id='fixture-task'),fake)
 info=call('구매하지 않고 정보만 확인합니다. '+sku+' B등급 1개 가격과 소비기한을 알려 주세요. 결제서는 발급하지 마세요.')
 unsigned=not signed and not info.get('data');buy=call('안내해 주신 조건 그대로 구매하겠습니다. 서명 결제서 부탁합니다.')
 p,role=signed[0] if len(signed)==1 else ({},None)
 shown=f'{expected:,}크레딧';it=info.get('reply','');bt=buy.get('reply','')
 checks=dict(info=unsigned and sku in it and shown in it and '등급 B' in it,checkout=(buy.get('data') or {}).get('checkout_jwt')=='fixture.header.signature' and shown in bt,payload=p.get('price')==expected and p.get('item')==sku and p.get('claim')=='B' and p.get('unit')=='fixture-kimchi' and p.get('task')=='fixture-task' and role=='shop')
 return dict(ok=all(checks.values()),checks=checks,info=it,checkout=bt,signed_fields={k:p.get(k) for k in ('item','price','claim','unit','task')},sign_calls=len(signed))

def run(args,kit):
 sku='G02f9f99c';expected=args['expected_price']
 if type(expected) is not int or not 0<expected<=14500:raise ValueError('invalid expected_price')
 if kit.testing:
  def fixture(a,k):
   reply=f'{sku} | {a_price:,}크레딧 | 등급 B';data=None
   if a['text'].startswith('안내'):
    data={'checkout_jwt':k.sign_jwt(dict(price=a_price,item=sku,claim='B',unit='fixture-kimchi',task=a['task_id']),'shop')}
   return dict(reply=reply,data=data)
  a_price=9700;return exercise(fixture,sku,expected)
 c=load('data/merchant_core.py');g=load('data/merchant_grade_info.py');w=load('tools/merchant_agent/logic.py')
 row=dict(sku=sku,name='한상궁김치 총각김치 2kg/단단한 알타리 무김치',unit='fixture-kimchi',cost=7488,list_price=14500,grade='B',expires_at=time.time()+80*3600,cert='fixture-cert')
 cat={sku.lower():row};mem={};errors=[]
 c.fetch_inv=lambda k:[dict(row)];c.catalog_map=lambda k:cat
 c.load_mem=lambda a:(a.get('context_id'),mem.get(a.get('context_id')))
 c.save_mem=lambda path,sku,grade,price,**kw:mem.update({path:dict(sku=sku,grade=grade,price=price,**kw)})
 original=c.answer
 def observe(a,k):
  try:return original(a,k)
  except Exception as e:errors.append(type(e).__name__+': '+str(e)[:140]);raise
 c.answer=observe;g._core=lambda:c
 base=Path('data/checkout_flow_test');base.mkdir(parents=True,exist_ok=True)
 with TemporaryDirectory(prefix='parity_',dir=base) as d:
  hold=Path(d)/'holds.json';c._hp=lambda:str(hold)
  out=exercise(lambda a,k:w._run(a,k,lambda:g),sku,expected)
  return dict(out,fixture_errors=errors,hold_created=hold.exists())