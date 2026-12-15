"""Public non-purchase A2A probes, preserving all checkout authority."""
from pathlib import Path
import httpx,json,hashlib,uuid
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent;URL='https://priced-expressed-glossary-starts.trycloudflare.com/'
paths=['checkout_state_v3.json','.kit/gas_budget_guard.sqlite3','.kit/kimchi_one_unit_20261125.sqlite3','kimchi_supply_intent.json','kimchi_checkout_state_v1.json','adoption_claim.json']
def hashes():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() if (ROOT/p).exists() else None for p in paths}
before=hashes();rows=[]
for text in ['G02f9f99c 가격 정보만 문의합니다. 구매아님, 서명하지 마세요.','한상궁 총각김치 2kg 가격만 알려 주세요. 비구매 문의입니다.','생선 가격 정보만 알려 주세요. 비구매입니다.']:
 ident='readonly-'+uuid.uuid4().hex
 body={'jsonrpc':'2.0','id':ident,'method':'message/send','params':{'message':{'messageId':ident,'role':'user','parts':[{'kind':'text','text':text}],'metadata':{'from':'owner-readonly-diagnostic'}}}}
 r=httpx.post(URL,json=body,timeout=95);r.raise_for_status();d=r.json();assert 'error' not in d,d;assert 'checkout_jwt' not in json.dumps(d),d;rows.append({'id':ident,'text':text,'response':d})
after=hashes();assert before==after,{'before':before,'after':after}
result={'public_url':URL,'read_only':True,'protected_state_unchanged':True,'before':before,'rows':rows};(OUT/'public-probes.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(result,ensure_ascii=True,indent=2))
