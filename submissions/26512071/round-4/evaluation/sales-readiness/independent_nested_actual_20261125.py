"""Actual generated checkout source; isolated ephemeral signing key, NOT live stock/JWT."""
import os,pathlib,json,tempfile,datetime,hashlib,types,copy,base64
from eth_account import Account
from eth_account.messages import encode_defunct
ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=ROOT/'evaluation/sales-readiness'/('final-checkout-'+datetime.datetime.now().strftime('%Y%m%dT%H%M%S'));OUT.mkdir()
p=ROOT/'tools/shop_checkout_status/logic.py';source=p.read_text(encoding='utf8');(OUT/'checkout-source.py').write_text(source,encoding='utf8')
unit={'unit': 'u-668328692249', 'sku': 'G0026722f', 'name': '무타공 클립형 키친타올 걸이 행주 홀더 건조대 조리도구 거치대 주방 수건 걸이', 'category': '주방용품>주방용품>주방수납정리/음식보관용품', 'list_price': 4500, 'kind': 'goods', 'cost': 3190, 'supplied_at': 1795535052, 'expires_at': None, 'grade': 'A', 'cert': {'cert': {'unit': 'u-668328692249', 'sku': 'G0026722f', 'shop': 'kimchyoungman', 'kind': 'goods', 'supplied_at': 1795535046, 'expires_at': None, 'grade': 'A'}, 'sig': 'noiVWnCgCkut2h4TqdAc+T8o8kZTz+1EGCgeGoFWEH9IrXKuDLp9mQIr2sbi5iRuvvQbRGIikHvgVWUI9wxNnhw='}}
account=Account.create()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def b64(x):return base64.urlsafe_b64encode(x).decode().rstrip('=')
def decode(x):return base64.urlsafe_b64decode(x+'='*((-len(x))%4))
class R:
 status_code=200
 def __init__(self,x):self.x=x
 def json(self):return copy.deepcopy(self.x)
def case(mode):
 ns={};exec(compile(source,str(p),'exec'),ns);signs=[];calls=[];u=copy.deepcopy(unit);u['grade']='B';price=4500
 if mode=='bad_grade':u['grade']='D'
 if mode=='expired':u['expires_at']=1
 if mode=='no_cert':u['cert']=''
 if mode=='flat_cert':u['cert']={'unit':u['unit'],'sku':u['sku'],'shop':'kimchyoungman','sig':'S'}
 if mode=='empty_nested':u['cert']['cert']={}
 if mode=='malformed_nested':u['cert']['cert']='not-an-object'
 if mode=='empty_sig':u['cert']['sig']=''
 if mode=='bad_sig_type':u['cert']['sig']=123
 if mode=='mismatched_cert':u['cert']['cert']['unit']='OTHER-UNIT'
 if mode=='mismatched_cert_sku':u['cert']['cert']['sku']='G00000000'
 if mode=='mismatched_cert_shop':u['cert']['cert']['shop']='other-shop'
 if mode=='missing_cert_sig':u['cert'].pop('sig')
 if mode=='bad_price':price=True
 if mode=='negative_price':price=-1
 def get(url,**kw):
  calls.append(url)
  if url.endswith('/api/inventory'):return R({'units':[] if mode=='empty' else [u]})
  if url.endswith('/api/catalog'):return R([{'sku':u['sku'],'list_price':price}])
  raise AssertionError('wrong endpoint '+url)
 def sign(payload,role):
  assert role=='shop'; saved=list(pathlib.Path('.').glob('checkout_state*.json'));assert saved,'no durable preintent'
  assert any(u['unit'] in x.read_text() and 'RESERVED' in x.read_text() for x in saved),'no reserved unit'
  assert payload['shop']=='kimchyoungman' and payload['item']==u['sku'] and payload['price']==4500 and payload['unit']==u['unit'] and payload['cert']==u['cert'] and payload['claim']==u['grade'] and payload['warranty_hours']==0
  msg=b64(canon({'alg':'EIP191','typ':'JWT'}))+'.'+b64(canon(payload))
  sig=account.sign_message(encode_defunct(text=msg)).signature
  jwt=msg+'.'+b64(sig);signs.append(jwt);return jwt
 ns['httpx']=types.SimpleNamespace(get=get)
 kit=types.SimpleNamespace(name='kimchyoungman',shop_url='https://fixture.invalid/shop',market='https://fixture.invalid',token=lambda r:'fixture-only',sign_jwt=sign)
 args={'task_id':'FIXTURE-TASK','data':{'sku':u['sku']},'text':''}
 if mode=='missing_sku':args['data']={}
 if mode=='offered_bad_price':args['data']['price']=-1
 if mode=='text_sku':args['data']={};args['text']=u['sku']
 if mode=='claim_mismatch':args['data']['claim']='A'
 if mode=='grade_mismatch':args['data']['grade']='A'
 prev=os.getcwd()
 with tempfile.TemporaryDirectory(dir=OUT) as td:
  os.chdir(td)
  try:
   if mode=='disk_fail': ns['save']=lambda x: (_ for _ in ()).throw(OSError('fixture disk failure'))
   if mode=='unknown':
    unknown={'schema':'checkout-state-v3','reservations':{'UNKNOWN-TASK':{'unit':u['unit'],'sku':u['sku'],'state':'RESERVED'}}}
    pathlib.Path('checkout_state_v3.json').write_text(json.dumps(unknown),encoding='utf8')
   result=ns['run'](args,kit);retry=None;other=None;crypto=False
   if mode=='unknown':assert json.loads(pathlib.Path('checkout_state_v3.json').read_text())==unknown,'unknown changed'
   if result.get('state')=='completed':
    jwt=result['data']['checkout_jwt'];h,body,s=jwt.split('.');crypto=Account.recover_message(encode_defunct(text=h+'.'+body),signature=decode(s))==account.address
    payload=json.loads(decode(body));assert payload['cert']==unit['cert'] and payload['claim']=='B'
    assert payload['task']==args['task_id'] and payload['item']==u['sku'] and payload['unit']==u['unit'] and payload['price']==4500 and type(payload['price']) is int
    assert payload['id']==kit.name and payload['shop_url']==kit.shop_url and payload['currency']=='credits' and type(payload['iat']) is int and payload['warranty_hours']==0
    assert decode(body)==canon(payload),'noncanonical jwt payload'
    retry=ns['run'](args,kit);other=ns['run'](dict(args,task_id='FIXTURE-OTHER'),kit)
    for field,value in (('price',4501),('claim','A'),('grade','A'),('sku','G00000000')):
     changed=dict(args,data=dict(args['data'],**{field:value}))
     assert ns['run'](changed,kit).get('state')!='completed','changed retry accepted '+field
    assert len(signs)==1,'changed retry resigned'
   passed=(crypto and len(signs)==1 and retry['data']['checkout_jwt']==result['data']['checkout_jwt'] and other['state']!='completed') if mode in ('normal','text_sku') else (not signs and result.get('state')!='completed')
   return {'passed':passed,'state':result.get('state'),'reason':result.get('reason'),'sign_count':len(signs),'crypto_verified':crypto,'retry_same_jwt':bool(retry and retry.get('data')==result.get('data')),'competing_state':other.get('state') if other else None,'calls':calls}
  except Exception as e:return {'passed':False,'error':type(e).__name__+': '+str(e),'sign_count':len(signs)}
  finally:os.chdir(prev)
report={'fixture_only':True,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'cases':{m:case(m) for m in ('normal','empty','bad_grade','expired','no_cert','bad_price','negative_price','disk_fail','missing_sku','offered_bad_price','text_sku','claim_mismatch','grade_mismatch','mismatched_cert','mismatched_cert_sku','mismatched_cert_shop','missing_cert_sig','flat_cert','empty_nested','malformed_nested','empty_sig','bad_sig_type','unknown')}}
report['all_passed']=all(x['passed'] for x in report['cases'].values());(OUT/'checkout-independent.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(json.dumps(dict(out=str(OUT),**report),indent=2))
