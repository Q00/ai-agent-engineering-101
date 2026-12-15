"""Independent source + real-schema crypto fixtures; never uses live wallet/network."""
import os,json,pathlib,tempfile,types,copy,base64,hashlib,sys
from eth_account import Account
from eth_account.messages import encode_defunct
ROOT=pathlib.Path(__file__).resolve().parents[3]
OUT=pathlib.Path(__file__).resolve().parent
source=(ROOT/'tools/shop_checkout_status/logic.py').read_text(encoding='utf-8-sig')
unit=json.loads((ROOT/'supply_intent.json').read_text())['result']['units'][0]
account=Account.create()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def enc(x):return base64.urlsafe_b64encode(x).decode().rstrip('=')
def dec(x):return base64.urlsafe_b64decode(x+'='*((-len(x))%4))
class R:
 status_code=200
 def __init__(self,x):self.x=x
 def json(self):return copy.deepcopy(self.x)
def case(mode):
 ns={'__file__':str(ROOT/'tools/shop_checkout_status/logic.py')};exec(compile(source,ns['__file__'],'exec'),ns)
 u=copy.deepcopy(unit);u['grade']='B';signs=[];calls=[]
 if mode=='expired':u['expires_at']=1
 if mode=='cert_string':u['cert']='bad'
 if mode=='cert_flat':u['cert']={'unit':u['unit'],'sig':'bad'}
 if mode=='cert_wrong':u['cert']['cert']['unit']='other'
 def get(url,**kw):
  calls.append(url)
  if url.endswith('/api/inventory'):return R({'units':[] if mode=='empty' else [u]})
  if url.endswith('/api/catalog'):return R([{'sku':u['sku'],'name':u['name'],'list_price':4500}])
  if url.endswith('/api/chain'):return R({'credit_wei':'1000000000000000'})
  raise AssertionError('unknown route '+url)
 def sign(p,role):
  assert role=='shop';st=json.loads(pathlib.Path('checkout_state_v3.json').read_text());assert st['reservations'][p['task']]['state']=='RESERVED'
  assert p['cert']==u['cert'] and p['claim']=='B' and p['price']==4500 and p['warranty_hours']==0
  msg=enc(canon({'alg':'EIP191','typ':'JWT'}))+'.'+enc(canon(p));jwt=msg+'.'+enc(account.sign_message(encode_defunct(text=msg)).signature);signs.append(jwt);return jwt
 kit=types.SimpleNamespace(name='kimchyoungman',shop_url='https://fixture.invalid',market='https://fixture.invalid',testing=False,token=lambda r:'fixture-only',sign_jwt=sign)
 # Imported httpx is shared with any hash-bound dependency, but only this isolated test process.
 import httpx
 original=httpx.get;httpx.get=get;ns['httpx']=httpx
 a={'task_id':'FIXTURE','data':{'sku':u['sku']},'text':u['sku']+' 구매합니다'}
 read_only={'general':'무엇을 파나요?','product':'키친타올 걸이 있나요? 가격 알려주세요. 결제하지 마세요','sku_price':u['sku']+' 가격 알려주세요, 결제하지마세요','sku_alone':u['sku'],'how_checkout':u['sku']+' checkout 방법?','negated':u['sku']+' 주문하지마세요','conditional':u['sku']+' 구매합니다, 예산에 맞으면','multi':u['sku']+' G00000000 구매합니다'}
 if mode in read_only:a['text']=read_only[mode];a['data']={}
 if mode=='initial_grade':a['data']['grade']='A'
 if mode=='initial_claim':a['data']['claim']='A'
 if mode=='initial_price':a['data']['price']=4501
 prev=os.getcwd()
 try:
  with tempfile.TemporaryDirectory(dir=OUT,delete=False) as td:
   os.chdir(td)
   if mode=='reserved':pathlib.Path('checkout_state_v3.json').write_text(json.dumps({'schema':'checkout-state-v3','reservations':{'prior':{'unit':u['unit'],'sku':u['sku'],'state':'RESERVED'}}}))
   if mode=='reserved_inquiry':
    pathlib.Path('checkout_state_v3.json').write_text(json.dumps({'schema':'checkout-state-v3','reservations':{'prior':{'unit':u['unit'],'sku':u['sku'],'state':'SIGNED'}}}));a['text']=u['sku']+' 가격 알려주세요'
   if mode=='corrupt_inquiry':pathlib.Path('checkout_state_v3.json').write_text('{bad');a['text']='무엇을 파나요?'
   before={p.name:p.read_bytes() for p in pathlib.Path('.').glob('*') if p.is_file()}
   result=ns['run'](a,kit);jwt=(result.get('data') or {}).get('checkout_jwt');positive=mode=='purchase'
   if positive:
    assert jwt and len(signs)==1
    h,b,s=jwt.split('.');assert Account.recover_message(encode_defunct(text=h+'.'+b),signature=dec(s))==account.address
    p=json.loads(dec(b));assert p['item']==u['sku'] and p['unit']==u['unit'] and p['task']=='FIXTURE'
    assert ns['run'](a,kit)['data']['checkout_jwt']==jwt
    for field,value in [('price',4501),('grade','A'),('claim','A'),('sku','G00000000')]:
     changed=copy.deepcopy(a);changed['data'][field]=value
     assert not (ns['run'](changed,kit).get('data') or {}).get('checkout_jwt'),'changed retry accepted '+field
    changed=copy.deepcopy(a);changed['task_id']='OTHER';assert not (ns['run'](changed,kit).get('data') or {}).get('checkout_jwt');assert len(signs)==1
   else:
    assert not jwt and not signs,'unexpected authority'
    if mode in read_only or mode.endswith('inquiry'):
     assert before=={p.name:p.read_bytes() for p in pathlib.Path('.').glob('checkout*') if p.is_file()},'read-only modified checkout state'
     if mode in ['general','product','sku_price','sku_alone']:assert u['sku'] in result.get('reply','') and '4500' in result.get('reply','')
     if mode in ['reserved_inquiry','corrupt_inquiry']:assert '판매가능 1개' not in result.get('reply','') and '등급 B' not in result.get('reply',''),'reserved/corrupt advertised available'
   return {'passed':True,'signs':len(signs),'result':result if not positive else {'crypto_verified':True}}
 except Exception as e:return {'passed':False,'error':type(e).__name__+': '+str(e),'signs':len(signs)}
 finally:os.chdir(prev);ns['httpx'].get=original
modes=['purchase','general','product','sku_price','sku_alone','how_checkout','negated','conditional','multi','initial_grade','initial_claim','initial_price','empty','expired','cert_string','cert_flat','cert_wrong','reserved','reserved_inquiry','corrupt_inquiry']
report={'fixture_only':True,'source_raw_sha256':hashlib.sha256((ROOT/'tools/shop_checkout_status/logic.py').read_bytes()).hexdigest(),'cases':{m:case(m) for m in modes}}
report['passed']=all(x['passed'] for x in report['cases'].values())
(OUT/'candidate-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=True,indent=2))
