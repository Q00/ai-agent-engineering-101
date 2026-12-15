from pathlib import Path
import json,hashlib,datetime,urllib.request,sqlite3
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'evaluation/sales-readiness'/('final-nested-readback-'+datetime.datetime.now().strftime('%Y%m%dT%H%M%S'));OUT.mkdir()
base='https://prepare-fashion-mono-booking.trycloudflare.com'
def fetch(path,body=None):
 req=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json','A2A-Version':'1.0'})
 with urllib.request.urlopen(req,timeout=40) as r:return json.load(r)
card=fetch('/.well-known/agent-card.json');(OUT/'public-card.json').write_text(json.dumps(card,ensure_ascii=False,indent=2),encoding='utf8')
body={'jsonrpc':'2.0','id':'nested-v8-no-sku','method':'SendMessage','params':{'message':{'messageId':'nested-v8-no-sku-20261125','role':'ROLE_USER','parts':[{'text':'No SKU selected. What information is needed? Do not issue checkout.'}]}}}
response=fetch('/',body);(OUT/'public-no-sku.json').write_text(json.dumps(response,ensure_ascii=False,indent=2),encoding='utf8')
forge=json.loads((ROOT/'tools/shop_checkout_status/forge.json').read_text())
actual={name:hashlib.sha256((ROOT/'tools/shop_checkout_status'/name).read_bytes()).hexdigest() for name in forge['sha256']}
assert actual==forge['sha256'],(actual,forge)
con=sqlite3.connect('file:'+(ROOT/'.kit/gas_budget_guard.sqlite3').as_posix()+'?mode=ro',uri=True)
counts={x[0]:con.execute('SELECT count(*) FROM '+x[0]).fetchone()[0] for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'")};con.close()
summary={'time':datetime.datetime.now().astimezone().isoformat(),'forge':forge,'hashes_match':True,'root_live_checkout_state_exists':(ROOT/'checkout_state_v3.json').exists(),'guard_counts':counts,'public_no_sku':response['result']['task']['status']['state'],'public_endpoint':base,'no_purchase_or_live_jwt_during_audit':True}
assert summary['public_no_sku']=='TASK_STATE_INPUT_REQUIRED'
(OUT/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8');print(json.dumps({'out':str(OUT),**summary},indent=2))
