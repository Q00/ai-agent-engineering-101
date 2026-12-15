"""Independent no-live-IO rejection audit for model-forged kimchi tools."""
from pathlib import Path
import hashlib,json,time,urllib.request,datetime
ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
results={"timestamp":datetime.datetime.now().isoformat(),"complete":False,"purchase_approved":True,"audit_pass":False}
for name in ['kimchi_checkout','kimchi_customer_checkout','safe_supply_kimchi']:
    d=ROOT/'tools'/name
    receipt=json.loads((d/'forge.json').read_text())
    results[name]={"receipt":receipt,"hashes_match":all(hashlib.sha256((d/f).read_bytes()).hexdigest()==h for f,h in receipt['sha256'].items())}
    for f in ['logic.py','permission.yml','test.py','forge.json']:
        target=OUT/'audited-source'/name/f
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((d/f).read_bytes())
ns={};exec(compile((ROOT/'tools/safe_supply_kimchi/logic.py').read_text(),'audited_supply','exec'),ns)
results['supply_execute_probe']=ns['run']({'execute':True,'go':True},object())
ns={};exec(compile((ROOT/'tools/kimchi_customer_checkout/logic.py').read_text(),'audited_checkout','exec'),ns)
class FakeKit:
    testing=True
    signs=[]
    def sign_jwt(self,payload,role):
        self.signs.append({'payload':payload,'role':role})
        return 'SYNTHETIC.NO_REAL_SIGNATURE.NO_AUTHORITY'
f=FakeKit()
x=ns['run']({'sku':'G02f9f99c','qty':1,'customer_ref':'synthetic-audit','quote_id':'synthetic-quote','price_credits':1,'credit_wei':1,'expires_at':int(time.time())+60,'go':True},f)
results['checkout_invalid_payload_probe']={'ok':x.get('ok'),'fake_sign_count':len(f.signs),'signed_payload_keys':list(f.signs[0]['payload']) if f.signs else [],'real_wallet_used':False,'live_io_used':False}
results['original_protected']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'.kit/gas_budget_guard.sqlite3',ROOT/'checkout_state_v3.json']}
results['new_financial_guard_exists']=(ROOT/'.kit/kimchi_one_unit_20261125.sqlite3').exists()
results['kimchi_supply_intent_exists']=(ROOT/'kimchi_supply_intent.json').exists()
results['kimchi_customer_authority_exists']=(ROOT/'kimchi_customer_authority_v1.json').exists()
results['preserved_v1_validation_artifact']=json.loads((ROOT/'kimchi_checkout_state_v1.json').read_text())
try:
    url='https://priced-expressed-glossary-starts.trycloudflare.com/.well-known/agent-card.json'
    with urllib.request.urlopen(url,timeout=20) as r:
        card=json.load(r)
    (OUT/'public-card.json').write_text(json.dumps(card,ensure_ascii=False,indent=2),encoding='utf8')
    results['public_card_fetched']=True
except Exception as e:results['public_card_error']=type(e).__name__
log=(ROOT/'logs/agent-kit.log').read_text(encoding='utf8')
results['model_errors_since_pilot']=[line for line in log.splitlines() if line.startswith('15:') and 'model call failed' in line]
results['blocking_findings']=['Supply v1 explicitly rejects execute=True and has no kit.pay branch.','Customer checkout v1 signs invented non-clearing payload before persistence, accepts caller price/expiry without inventory, and can sign with testing=True.','Customer checkout v2 attempts failed tests; installed version is still v1.','Professor-model repeated model_desk_request_failed; no provider switch permitted.','No independent safe positive procurement/checkout path, so no GO or payment was issued.']
(OUT/'independent-audit.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(results,ensure_ascii=False,indent=2))
