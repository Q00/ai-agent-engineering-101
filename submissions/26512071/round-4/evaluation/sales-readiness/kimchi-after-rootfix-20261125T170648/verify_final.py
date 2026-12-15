import httpx,json,hashlib,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];out=Path(__file__).resolve().parent
r=httpx.get('https://priced-expressed-glossary-starts.trycloudflare.com/.well-known/agent-card.json',timeout=30);r.raise_for_status();card=r.json();food=[x for x in card['products'] if x['sku']=='G02f9f99c']
assert len(food)==1 and food[0]['stock']==1 and food[0]['grade']=='C' and food[0]['price']==14500 and food[0]['tokrw']==14.5 and food[0]['expires_at']>time.time()
assert any(x['sku']=='G0026722f' for x in card['products'])
(out/'public-card-final.json').write_text(json.dumps(card,ensure_ascii=False,indent=2),encoding='utf8')
tools={}
for n in ['safe_supply_kimchi','kimchi_customer_checkout','shop_checkout_status','publish_shop_card']:
 p=ROOT/'tools'/n;f=json.loads((p/'forge.json').read_text());assert all(hashlib.sha256((p/k).read_bytes()).hexdigest()==h for k,h in f['sha256'].items());tools[n]={'version':f['version'],'sha256':f['sha256']}
summary={'status':'PURCHASE_AND_PUBLIC_FOOD_STOCK_VERIFIED','tools':tools,'public_url':'https://priced-expressed-glossary-starts.trycloudflare.com','products_count':len(card['products']),'food':food[0],'checkout_unencumbered':not (ROOT/'kimchi_checkout_state_v1.json').exists(),'legacy_db_hash':hashlib.sha256((ROOT/'.kit/gas_budget_guard.sqlite3').read_bytes()).hexdigest(),'legacy_checkout_hash':hashlib.sha256((ROOT/'checkout_state_v3.json').read_bytes()).hexdigest()}
assert summary['checkout_unencumbered']
(out/'completion-manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(summary,ensure_ascii=True,indent=2))
