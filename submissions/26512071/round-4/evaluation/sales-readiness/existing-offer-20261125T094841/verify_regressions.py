"""Independent rejection/regression evidence only; isolated fake kit and HTTP."""
import pathlib,json,hashlib,os,tempfile,types,copy,shutil
ROOT=pathlib.Path(__file__).resolve().parents[3];OUT=pathlib.Path(__file__).resolve().parent
import httpx
original=httpx.get
kit=types.SimpleNamespace(testing=False,name='kimchyoungman',shop_url='https://fixture.invalid',market='https://fixture.invalid',token=lambda role:'fixture-only')
unit={'unit':'u-668328692249','sku':'G0026722f','grade':'A','list_price':4500,'cert':{'cert':{'unit':'u-668328692249','sku':'G0026722f','shop':'kimchyoungman','kind':'goods','grade':'A','supplied_at':1,'expires_at':None},'sig':'FIXTURE'},'name':'fixture goods','expires_at':None}
class R:
 status_code=200
 def __init__(self,data):self.data=data
 def json(self):return copy.deepcopy(self.data)
routes=[]
def get(url,**kw):
 routes.append(url)
 if url.endswith('/api/inventory'):return R({'units':[unit]})
 if url.endswith('/api/chain'):return R({'credit_wei':1000000000000000})
 if url.endswith('/api/shops'):return R({'shops':[{'name':'kimchyoungman','url':kit.shop_url,'pubkey':'fixture-only'}]})
 raise AssertionError('invented_endpoint:'+url)
httpx.get=get
report={'fixture_only':True,'cases':{},'sources':{}}
old=os.getcwd()
try:
 td=tempfile.mkdtemp(prefix='independent-negative-',dir=OUT);os.chdir(td)
 for name in ['shop_checkout_status','publish_shop_card','existing_offer_validate']:
  src=ROOT/'tools'/name/'logic.py';raw=src.read_bytes();dest=OUT/'failed-source'/name;dest.mkdir(parents=True,exist_ok=True)
  for f in ['logic.py','permission.yml','test.py','forge.json']:shutil.copy2(src.parent/f,dest/f)
  report['sources'][name]=hashlib.sha256(raw).hexdigest()
  ns={};exec(compile(raw.decode('utf-8-sig'),str(src),'exec'),ns)
  if name=='shop_checkout_status':
   rec={'sku':unit['sku'],'unit':unit['unit'],'state':'SIGNED','jwt':'ephemeral.placeholder.fixture','payload':{}}
   b=json.dumps({'schema':'checkout-state-v3','reservations':{'q4':rec}}).encode();pathlib.Path('checkout_state_v3.json').write_bytes(b)
   ns['SH']=hashlib.sha256(b).hexdigest();ns['JH']=hashlib.sha256(rec['jwt'].encode()).hexdigest()
   result=ns['run']({'text':unit['sku']+' 구매합니다','task_id':'fixture-customer','data':{'sku':unit['sku']}},kit)
   report['cases']['gateway_real_units_schema']={'expected':'completed exact pre-existing fixture offer','actual':result,'passed':bool(result.get('data',{}).get('checkout_jwt')),'claim_exists':pathlib.Path('adoption_claim.json').exists()}
  if name=='publish_shop_card':
   pathlib.Path('adoption_claim.json').write_text('{corrupt',encoding='utf-8');result=ns['run']({},kit)
   report['cases']['publisher_corrupt_claim']={'expected':'no available offer','actual':result,'passed':result.get('products')==0}
  if name=='existing_offer_validate':
   result=ns['run']({},kit)
   report['cases']['helper_uses_official_routes']={'expected':'only /api/inventory /api/shops /api/chain plus local authority','actual':result,'passed':'invented_endpoint' not in json.dumps(result)}
 report['mock_routes']=routes;report['ready']=all(x['passed'] for x in report['cases'].values())
finally:os.chdir(old);httpx.get=original
(OUT/'independent-regressions.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=True,indent=2))
