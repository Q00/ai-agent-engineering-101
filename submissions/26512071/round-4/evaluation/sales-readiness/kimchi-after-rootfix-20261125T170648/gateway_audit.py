"""Independent exact installed food gateway tests; all IO/keys fake."""
from pathlib import Path
import os,json,time,types,tempfile,shutil,hashlib
from unittest.mock import patch
import httpx
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent;P=ROOT/'tools/shop_checkout_status/logic.py'
def case(mode):
 ns={};exec(compile(P.read_bytes(),str(P),'exec'),ns);now=int(time.time());signs=[]
 u={'unit':'FIXTURE-FOOD','sku':'G02f9f99c','kind':'food','name':'한상궁김치 총각김치 2kg','grade':'B','list_price':14500,'expires_at':now+3600}
 u['cert']={'cert':{'unit':u['unit'],'sku':u['sku'],'shop':'kimchyoungman','kind':'food','supplied_at':now-10,'expires_at':u['expires_at'],'grade':'A'},'sig':'fixture-certificate'}
 if mode=='expired':u['expires_at']=now-1
 class R:
  status_code=200
  def __init__(self,x):self.x=x
  def json(self):return self.x
 def get(url,**kw):
  if url.endswith('/api/inventory'):return R({'units':[] if mode=='empty' else [u]})
  if url.endswith('/api/catalog'):return R([{'sku':u['sku'],'name':u['name'],'list_price':14500}])
  if url.endswith('/api/chain'):return R({'credit_wei':10**15})
  raise AssertionError('unknown route '+url)
 def sign(p,role):
  st=json.loads(Path('kimchi_checkout_state_v1.json').read_text());assert st['reservations']['fixture-task']['state']=='RESERVED';assert p['unit']==u['unit'] and p['item']==u['sku'] and p['claim']=='B';signs.append(p);return 'FIXTURE-SIGNATURE'
 k=types.SimpleNamespace(testing=False,name='kimchyoungman',market='https://fixture.invalid',shop_url='https://fixture.invalid/shop',token=lambda r:'fixture',sign_jwt=sign)
 a={'text':'G02f9f99c 가격 정보만, 구매아님','data':{'sku':u['sku']},'task_id':'fixture-task'}
 if mode=='normal_buy':a['text']='한상궁 총각김치 2kg 구매합니다';a['data'].update(intent='buy',qty=1,price=14500,claim='B')
 if mode=='contradictory':a['data']['intent']='buy'
 if mode=='sku_only':a={'data':{'sku':u['sku']}}
 if mode=='generic_kimchi':a={'text':'김치 가격 알려줘'}
 if mode=='unrelated':a={'text':'생선 가격 알려줘'}
 if mode=='mixed':a={'text':'G02f9f99c G0026722f 가격 정보만'}
 if mode=='unknown':a={'text':'G99999999 가격 정보만','data':{'sku':'G99999999'}}
 cwd=os.getcwd()
 with tempfile.TemporaryDirectory(dir=OUT) as td:
  try:
   for name in ['kimchi_customer_checkout']:
    shutil.copytree(ROOT/'tools'/name,Path(td)/'tools'/name)
   for version in [34]:
    shutil.copytree(ROOT/'tools/.deprecated'/('shop_checkout_status@'+str(version)),Path(td)/'tools/.deprecated'/('shop_checkout_status@'+str(version)))
   os.chdir(td)
   with patch.object(httpx,'get',get):r=ns['run'](a,k)
   if mode=='normal_buy':assert (r.get('data')or{}).get('checkout_jwt')=='FIXTURE-SIGNATURE' and len(signs)==1,r
   elif mode in ['unrelated','mixed','unknown']:
    assert not signs and not (r.get('data')or{}).get('checkout_jwt'),r
    assert (r.get('data')or{}).get('sku')!='G02f9f99c' or (r.get('data')or{}).get('stock')==0,r
   else:
    assert not signs and not Path('kimchi_checkout_state_v1.json').exists(),r
    d=r.get('data')or r
    assert d.get('stock',d.get('available'))==(0 if mode in ['empty','expired'] else 1),r
    if mode not in ['empty','expired']:assert d.get('sku')==u['sku'] and d.get('grade')=='B' and d.get('list_price',d.get('price'))==14500 and d.get('expires_at')==u['expires_at'],r
   return {'passed':True,'sign_count':len(signs),'result':r}
  except Exception as e:return {'passed':False,'sign_count':len(signs),'error':str(e)}
  finally:os.chdir(cwd)
modes=['info','contradictory','sku_only','generic_kimchi','empty','expired','unrelated','mixed','unknown','normal_buy'];r={'source_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'cases':{m:case(m) for m in modes}};r['all_passed']=all(x['passed'] for x in r['cases'].values());(OUT/'gateway-audit.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(r,ensure_ascii=True,indent=2))
