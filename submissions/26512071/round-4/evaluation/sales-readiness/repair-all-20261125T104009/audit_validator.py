"""Independent diagnostics only: no business-source writes, network or real signing."""
from pathlib import Path
import json, hashlib, copy, base64, types, os
from eth_account import Account
from eth_account.messages import encode_defunct
ROOT=Path(__file__).resolve().parents[3]
os.chdir(ROOT)
OUT=Path(__file__).parent
before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in map(Path,['checkout_state_v3.json','adoption_claim.json','.kit/gas_budget_guard.sqlite3'])}
source=Path('tools/existing_offer_validate/logic.py').read_text(encoding='utf-8-sig')
ns={'__name__':'independent_validator'};exec(compile(source,'actual_validator','exec'),ns)
original=json.loads(Path('checkout_state_v3.json').read_text(encoding='utf-8'))
payload=copy.deepcopy(original['reservations']['q4']['payload'])
account=Account.create()
def enc(x):return base64.urlsafe_b64encode(json.dumps(x,separators=(',',':')).encode()).decode().rstrip('=')
def sign(p):
 msg=enc({'alg':'EIP191','typ':'JWT'})+'.'+enc(p)
 return msg+'.'+base64.urlsafe_b64encode(account.sign_message(encode_defunct(text=msg)).signature).decode().rstrip('=')
token=sign(payload)
fixture={'reservations':{'q4':{'jwt':token,'payload':payload,'sku':payload['item'],'unit':payload['unit'],'state':'SIGNED'}}}
unit={'unit':payload['unit'],'sku':payload['item'],'name':'fixture kitchen holder','grade':'A','list_price':4500,'cert':copy.deepcopy(payload['cert']),'kind':'goods','expires_at':None}
kit=types.SimpleNamespace(testing=False,shop_url=payload['shop_url'],address=lambda role:account.address,market='https://fixture.invalid')
routes=[]
def get(k,path):
 routes.append(path)
 if path=='/api/inventory':return {'units':[unit]}
 if path=='/api/chain':return {'credit_wei':10**15}
 raise AssertionError('nonexistent_route:'+path)
ns['_state']=lambda:copy.deepcopy(fixture);ns['_get']=get
if 'JH' in ns:ns['JH']=hashlib.sha256(token.encode()).hexdigest()
results={}
results['positive']=ns['run']({},kit)
assert results['positive'].get('verified') is True,results['positive']
assert 'jwt' not in results['positive'],'public_run_leaks_authority'
for label,mutate in [('grade_mismatch',lambda:unit.update(grade='B')),('price_mismatch',lambda:unit.update(list_price=4501)),('cert_mismatch',lambda:unit.update(cert={'cert':{},'sig':'bad'}))]:
 old=copy.deepcopy(unit);mutate();r=ns['run']({},kit);results[label]=r;assert r.get('verified') is False,(label,r);unit.clear();unit.update(old)
old=fixture['reservations']['q4']['jwt'];parts=old.split('.');parts[2]=parts[2][:-2]+'AA';fixture['reservations']['q4']['jwt']='.'.join(parts)
r=ns['run']({},kit);results['signature_tamper_hash']=r;assert r.get('verified') is False,r
if 'JH' in ns:ns['JH']=hashlib.sha256(fixture['reservations']['q4']['jwt'].encode()).hexdigest()
r=ns['run']({},kit);results['signature_tamper_crypto']=r;assert r.get('verified') is False,r
fixture['reservations']['q4']['jwt']=old
if 'JH' in ns:ns['JH']=hashlib.sha256(old.encode()).hexdigest()
fixture['reservations']['q4']['state']='UNKNOWN';r=ns['run']({},kit);assert r.get('verified') is False;results['unknown_reservation_rejected']=True
fixture['reservations']['q4']['state']='SIGNED'
fixture['reservations']['q4']['payload']['price']=1;r=ns['run']({},kit);assert r.get('verified') is False;results['row_payload_tamper_rejected']=True
fixture['reservations']['q4']['payload']['price']=4500
ns['_get']=lambda *a:(_ for _ in ()).throw(AssertionError('testing_reached_io'))
kit.testing=True;r=ns['run']({},kit);assert r.get('verified') is False
results['testing_no_io']=True
results['routes']=routes
results['source_sha256']=hashlib.sha256(Path('tools/existing_offer_validate/logic.py').read_bytes()).hexdigest()
after={str(p):hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in map(Path,before)}
assert before==after,(before,after)
results['protected_unchanged']=before
(OUT/'validator-audit.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
print(json.dumps(results,indent=2))
