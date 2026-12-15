from pathlib import Path
import json,urllib.request,uuid,datetime,hashlib,concurrent.futures
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
BASE='https://priced-expressed-glossary-starts.trycloudflare.com'
files=['checkout_state_v3.json','checkout_issued.json','checkout_journal.json','checkout_preintent.json','checkout_reservation.json','adoption_claim.json','.kit/gas_budget_guard.sqlite3']
def protected():return {x:hashlib.sha256((ROOT/x).read_bytes()).hexdigest() if (ROOT/x).exists() else None for x in files}
def fetch(path,body=None):
 req=urllib.request.Request(BASE+path,data=None if body is None else json.dumps(body,ensure_ascii=False).encode(),headers={'Content-Type':'application/json','A2A-Version':'1.0'})
 with urllib.request.urlopen(req,timeout=110) as r:return json.load(r)
def probe(text):
 ident='diagnostic-routing-'+uuid.uuid4().hex
 body={'jsonrpc':'2.0','id':ident,'method':'SendMessage','params':{'message':{'messageId':ident,'role':'ROLE_USER','parts':[{'text':text}]}}}
 start=datetime.datetime.now().astimezone().isoformat()
 try:r=fetch('/',body);error=None
 except Exception as e:r=None;error=repr(e)
 out={'id':ident,'at':start,'body':body,'response':r,'error':error}
 (HERE/(ident+'.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8');return out
before=protected();card=fetch('/.well-known/agent-card.json')
texts=['총각김치 2kg 재고와 가격만 알려주세요. 구매하지 않습니다.','생선과 조리·가공 견과류 재고와 가격만 문의합니다. 구매하지 않습니다.','G0026722f 가격만 문의합니다. 구매하지 않습니다.']
# Sequential to allow a pending model deferral to finish without duplicate messages.
results=[probe(t) for t in texts]
after=protected();summary={'card':card,'before':before,'after':after,'protected_unchanged':before==after,'results':results}
(HERE/'public-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(summary,ensure_ascii=False))
assert before==after
