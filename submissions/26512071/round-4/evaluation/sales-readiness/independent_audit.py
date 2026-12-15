"""Read-only independent audit of real generated artifacts; no wallet/signer.
Synthetic probes below are explicitly not stock, transfers, or valid JWTs.
"""
from pathlib import Path
import json, hashlib, ast, types, tempfile, os, sys, urllib.request
from datetime import datetime, timezone, timedelta
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent
report={'observed_at':datetime.now(timezone.utc).isoformat(),'acceptance':'BLOCKED_NOT_SALES_READY','synthetic_probes_not_market_evidence':True,'tools':{}}
for name in ('inspect_market_cards','safe_supply_one','shop_checkout_status'):
    p=ROOT/'tools'/name
    report['tools'][name]={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in p.iterdir() if f.is_file()}
    logic=(p/'logic.py').read_text(encoding='utf-8')
    if name=='safe_supply_one':
        ns={}; exec(compile(logic,str(p/'logic.py'),'exec'),ns)
        prev=os.getcwd()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            os.chdir(tmp)
            try:
                report['supply_execute_probe']=ns['run']({'sku':'SYNTHETIC-SKU','execute':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':20},object())
            finally: os.chdir(prev)
        report['supply_has_kit_pay_call']=any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='kit' and n.func.attr=='pay' for n in ast.walk(ast.parse(logic)))
    if name=='shop_checkout_status':
        report['checkout_static_findings']={
          'requires_order': 'not isinstance(order, dict)' in logic,
          'wrong_inventory_path': '/api/shop/inventory' in logic,
          'signature_before_reservation_write': logic.find('kit.sign_jwt(')<logic.find('state["reservations"][key]='),
          'has_positive_test_assertion': 'completed' in (p/'test.py').read_text(),
        }
req=urllib.request.Request('https://market.ourolabs.ai/api/agents',headers={'User-Agent':'sales-readiness-independent-audit'})
registry=json.load(urllib.request.urlopen(req,timeout=25))
rows=[a for a in registry['agents'] if a.get('name')=='kimchyoungman']
report['registry_own']=rows
if len(rows)==1:
    req=urllib.request.Request(rows[0]['card'],headers={'User-Agent':'sales-readiness-independent-audit'})
    card=json.load(urllib.request.urlopen(req,timeout=25))
    (OUT/'public-card-readback.json').write_text(json.dumps(card,ensure_ascii=False,indent=2),encoding='utf-8')
    report['public_card_sha256']=hashlib.sha256(json.dumps(card,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    report['public_card_description']=card.get('description')
react=[json.loads(x) for x in (ROOT/'logs/react.jsonl').read_text(encoding='utf-8').splitlines()]
report['recent_moves']=react[-8:]
for row in reversed(react):
    if row.get('action')=='shop_inventory_read':
        report['last_real_inventory_observation']={'ts':row['ts'],'observation':json.loads(row['observation'])}; break
report['next_supply_window_kst']=datetime.fromtimestamp(1795531407,timezone(timedelta(hours=9))).isoformat()
report['remaining_gates']=['Real procurement unavailable: generated v2 intentionally has no kit.pay path; official kit pay_limit bounds value only, not gas','Checkout v1 wrong endpoint/order prerequisite/sign-before-reserve/no positive selftest; operator explicitly prohibited actual issuance pending correction','No settled supply tx or actual stock unit acquired','No independently valid real-stock checkout','No sales-ready storefront claim justified']
(OUT/'independent-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='recent_moves'},ensure_ascii=False,indent=2))
