from pathlib import Path
import urllib.request,json,datetime,hashlib,sqlite3
r=Path(__file__).resolve().parents[3];e=Path(__file__).resolve().parent
body={'jsonrpc':'2.0','id':'no-sku-post-stock','method':'SendMessage','params':{'message':{'messageId':'no-sku-post-stock-20261125','role':'ROLE_USER','parts':[{'text':'No SKU selected. What information is needed? Do not issue checkout.'}]}}}
q=urllib.request.Request('https://prepare-fashion-mono-booking.trycloudflare.com/',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','A2A-Version':'1.0'})
out=json.load(urllib.request.urlopen(q,timeout=30))
(e/'public-no-sku-readback.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
assert out['result']['task']['status']['state']=='TASK_STATE_INPUT_REQUIRED',out
p=e/'purchase-summary.json';d=json.loads(p.read_text(encoding='utf-8'))
d.update({'last_observed':datetime.datetime.now().isoformat(),'checkout_status':'BLOCKED_REAL_CERT_SCHEMA_MISMATCH','checkout_source_sha256':hashlib.sha256((r/'tools/shop_checkout_status/logic.py').read_bytes()).hexdigest(),'checkout_repair':'Requested via operating agent at 00:45. Read tool succeeded; model desk request failed eight consecutive calls 00:46:09..00:53:46. No private provider fallback or manual business code edit. Independent nested-cert positive fixture reproduces rejection.','checkout_fixture_report':'../final-checkout-20261125T004931/checkout-independent.json','public_no_sku':'TASK_STATE_INPUT_REQUIRED','live_checkout_authorities_created':(r/'checkout_state_v3.json').exists(),'runtime_process':'proc_4e892362842a','public_endpoint':'https://prepare-fashion-mono-booking.trycloudflare.com','public_card_description':'Default bare card; no publication performed'})
p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(d))
con=sqlite3.connect('file:'+(r/'.kit/gas_budget_guard.sqlite3').as_posix()+'?mode=ro',uri=True)
print('guard counts',[(x[0],con.execute('SELECT count(*) FROM '+x[0]).fetchone()[0]) for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]);con.close()
