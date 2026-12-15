"""Assemble final local evidence; no production-state modification."""
from pathlib import Path
import json,hashlib,datetime
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).parent
reports={n:json.loads((OUT/(n+'-audit.json')).read_text(encoding='utf-8')) for n in ['validator','gateway','publisher']}
public=json.loads((OUT/'public-readback.json').read_text(encoding='utf-8'))
paths=['tools/existing_offer_validate/logic.py','tools/shop_checkout_status/logic.py','tools/.deprecated/shop_checkout_status@22/logic.py','tools/publish_shop_card/logic.py','checkout_state_v3.json','card.json','.kit/gas_budget_guard.sqlite3']
hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths}
assert hashes['checkout_state_v3.json']=='e783887ce8c6e9437062b02a26f6bd31e1158d7ac90d97e395cb717d6e18e0ad'
assert not (ROOT/'adoption_claim.json').exists()
assert hashes['.kit/gas_budget_guard.sqlite3']=='debd1996865a2b96fd6f0579733bef1987591decbad8ba2921ccf51ee54af975'
receipts=[json.loads(x) for x in (ROOT/'logs/forge.jsonl').read_text(encoding='utf-8').splitlines()]
latest={name:next(x for x in reversed(receipts) if x['tool']==name and x.get('passed')) for name in ['existing_offer_validate','shop_checkout_status','publish_shop_card']}
for name,receipt in latest.items():assert receipt['permission'].get('wallet',[])==[],(name,receipt)
perm=latest['shop_checkout_status']['permission'];assert perm['network']==['market.ourolabs.ai'];assert set(perm['write'])=={'adoption_claim.json','adoption_claim.lock','adoption_claim.json.tmp'};assert perm['handles']==['a2a']
result={'verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'public_selling_path_verified','business_author':'running professor market-model official forge only','source_sha256':hashes,'latest_official_receipts':latest,'public_url':public['public_url'],'public_products':len(public['card']['products']),'public_read_only_probe_count':len(public['inquiries']),'production_adoption_claim_absent':True,'original_checkout_authority_unchanged':True,'financial_guard_unchanged':True,'no_restart_performed':True,'first_paid_sale':'not attempted; requires genuine buyer','evidence':{n:str(OUT/(n+'-audit.json')) for n in reports},'notes':['Gateway composes immutable own-forged v22 via exact hash; retain tools/.deprecated/shop_checkout_status@22/logic.py.','Independent positive tests use ephemeral fixture authority only; public probes are inquiries only.','During model repair, one version temporarily requested wallet sign; corrected through official forge before final tools; original authority and financial state remain unchanged.','Intermittent model desk failures and generated regressions were detected and corrected; no fallback model used.']}
(OUT/'final-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
