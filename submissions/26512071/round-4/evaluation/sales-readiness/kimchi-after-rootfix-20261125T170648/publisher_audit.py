"""Independent publisher tests on actual gateway; all HTTP fake, no wallet."""
from pathlib import Path
import os,json,time,tempfile,shutil,types,hashlib
from unittest.mock import patch
import httpx
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent;P=ROOT/'tools/publish_shop_card/logic.py'
def case(mode):
 ns={};exec(compile(P.read_bytes(),str(P),'exec'),ns);now=int(time.time());u={'unit':'FIXTURE-FOOD','sku':'G02f9f99c','name':'한상궁 총각김치 2kg','grade':'C','kind':'food','list_price':14500,'expires_at':float(now+3600)}
 class R:
  status_code=200
  def __init__(self,x):self.x=x
  def json(self):return self.x
 def get(url,**kw):
  if url.endswith('/api/inventory'):return R({'units':[u]})
  if url.endswith('/api/catalog'):return R([{'sku':u['sku'],'name':u['name'],'list_price':14500}])
  if url.endswith('/api/chain'):return R({'credit_wei':True if mode=='credit_bool' else 10**15})
  if url.endswith('/.well-known/agent-card.json'):return R(json.loads(Path('card.json').read_text()))
  raise AssertionError(url)
 k=types.SimpleNamespace(testing=False,market='https://fixture.invalid',shop_url='https://fixture.invalid/shop',token=lambda r:'fixture')
 cwd=os.getcwd()
 with tempfile.TemporaryDirectory(dir=OUT) as td:
  try:
   for sub in ['shop_checkout_status','.deprecated/shop_checkout_status@34']:
    shutil.copytree(ROOT/'tools'/sub,Path(td)/'tools'/sub)
   os.chdir(td);Path('card.json').write_text('{"name":"fixture","products":[]}');before=Path('card.json').read_bytes()
   if mode=='reserved':Path('kimchi_checkout_state_v1.json').write_text(json.dumps({'schema':'kimchi-checkout-v1','reservations':{'buyer':{'state':'SIGNED','unit':u['unit'],'sku':u['sku'],'jwt':'FIXTURE'}}}))
   if mode=='corrupt':Path('kimchi_checkout_state_v1.json').write_text('{')
   if mode=='hash_mismatch':Path('tools/shop_checkout_status/logic.py').write_text('tampered')
   with patch.object(httpx,'get',get):r=ns['run']({},k)
   if mode in ['hash_mismatch','credit_bool']:assert r.get('ok') is False and Path('card.json').read_bytes()==before,r
   else:
    assert r.get('ok') is True and r.get('public_readback') is True,r;ps=r['products'];assert len(ps)==(1 if mode=='normal' else 0),r
    if mode=='normal':assert ps[0]['sku']==u['sku'] and ps[0]['grade']=='C' and ps[0]['tokrw']==14.5 and ps[0]['fees_separate'] is True,r
   return {'passed':True}
  except Exception as e:return {'passed':False,'error':str(e)}
  finally:os.chdir(cwd)
r={'source_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'cases':{m:case(m) for m in ['normal','reserved','corrupt','hash_mismatch','credit_bool']}};r['all_passed']=all(x['passed'] for x in r['cases'].values());(OUT/'publisher-audit.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
