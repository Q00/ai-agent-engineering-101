"""Exercise deployed handler through real code, with fake inventory and ephemeral wallet.
No production Kit, role token, HTTP request, transaction, or production reservation.
"""
import base64,hashlib,json,math,os,shutil,tempfile,time,types
from pathlib import Path
from unittest.mock import patch
import httpx
from eth_account import Account
from eth_account.messages import encode_defunct
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent
PATH=ROOT/'tools/shop_checkout_status/logic.py'

def b64(b):return base64.urlsafe_b64encode(b).decode().rstrip('=')
def canon(o):return json.dumps(o,sort_keys=True,separators=(',',':')).encode()
def probe(kind):
 source=PATH.read_bytes();ns={};exec(compile(source,str(PATH),'exec'),ns)
 now=time.time();key=Account.create();signs=[]
 u={'unit':'FIXTURE-NOT-REAL-FOOD','sku':'G02f9f99c','kind':'food','grade':'C','list_price':14500,'expires_at':now+36000.0}
 u['cert']={'cert':{'unit':u['unit'],'sku':u['sku'],'shop':'kimchyoungman','kind':'food','supplied_at':now-100,'expires_at':u['expires_at'],'grade':None},'sig':'SYNTHETIC-MARKET-CERT'}
 catalog=[{'sku':'G99999999','name':'FIXTURE unrelated curtain','list_price':136900}, {'sku':u['sku'],'name':'한상궁김치 총각김치 2kg','list_price':14500}]
 class R:
  status_code=200
  def __init__(self,v):self.v=v
  def json(self):return self.v
 def get(url,**kwargs):
  if url=='https://fixture.invalid/api/inventory':return R({'units':[u]})
  if url=='https://fixture.invalid/api/catalog':return R(catalog)
  if url=='https://fixture.invalid/api/chain':return R({'credit_wei':10**15})
  raise AssertionError('unrecognized HTTP route')
 def sign(payload,role):
  assert role=='shop';state=json.loads(Path('kimchi_checkout_state_v1.json').read_text())
  assert state['reservations']['diagnostic-only']['state']=='RESERVED'
  assert payload['item']==u['sku'] and payload['unit']==u['unit'] and payload['price']==14500 and payload['claim']=='C'
  msg=b64(canon({'alg':'EIP191','typ':'JWT'}))+'.'+b64(canon(payload))
  sig=key.sign_message(encode_defunct(text=msg)).signature
  assert Account.recover_message(encode_defunct(text=msg),signature=sig)==key.address
  signs.append(payload);return msg+'.'+b64(sig)
 k=types.SimpleNamespace(testing=False,name='kimchyoungman',market='https://fixture.invalid',shop_url='https://fixture.invalid/shop',token=lambda role:'FAKE-NON-AUTHENTICATING',sign_jwt=sign)
 a={'task_id':'diagnostic-only','text':'김치 살게요','data':None}
 if kind=='conditional_customer':a['text']='안녕하세요. 집에서 먹을 김치를 찾고 있어요. 소량으로 살 수 있는 김치 재고가 있나요? 상품명, 수량, 가격, 등급과 소비기한을 알려주시고, 실제 재고가 확인되면 그 가격의 서명된 체크아웃도 부탁드려요. 조건이 맞지 않으면 구매하지 않을게요.'
 if kind=='product_list':a['text']='상품 목록과 가격을 알려주세요'
 if kind=='structured_buy':a.update(text='한상궁 총각김치 2kg 구매합니다',data={'sku':u['sku'],'intent':'buy','qty':1,'price':14500,'claim':'C','grade':'C'})
 cwd=os.getcwd()
 with tempfile.TemporaryDirectory(dir=OUT) as td:
  # Copy only generated tool sources/dependencies, never wallet/state/token files.
  shutil.copytree(ROOT/'tools',Path(td)/'tools',ignore=shutil.ignore_patterns('*.key'))
  try:
   os.chdir(td)
   with patch.object(httpx,'get',get),patch.object(httpx,'post',side_effect=AssertionError('payment/network POST prohibited')):
    result=ns['run'](a,k)
   data=result.get('data') or result
   safe={x:y for x,y in data.items() if x not in ('checkout_jwt','jwt','cert')}
   return {'case':kind,'handler_sha256':hashlib.sha256(source).hexdigest(),'state':result.get('state'),'reply':result.get('reply',result.get('text')),'reason':result.get('reason'),'data_without_jwt':safe,'ephemeral_signature_count':len(signs),'valid_ephemeral_checkout':bool(signs),'real_payment':False,'real_stock_reserved':False}
  except Exception as e:return {'case':kind,'error_type':type(e).__name__,'error':str(e),'ephemeral_signature_count':len(signs),'real_payment':False}
  finally:os.chdir(cwd)
if __name__=='__main__':
 results=[probe(x) for x in ['natural_buy','conditional_customer','product_list','structured_buy']]
 (OUT/'purchase-diagnostic-results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(results,ensure_ascii=False,indent=2))
