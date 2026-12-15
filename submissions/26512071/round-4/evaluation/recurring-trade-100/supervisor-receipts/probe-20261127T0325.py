"""Read-only supervisor acceptance: exact sale and guarded non-purchase."""
import os,sys,json,hashlib,datetime,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
H=ROOT/'evaluation/recurring-trade-100'
sys.path[:0]=[str(ROOT),str(H),str(ROOT.parents[2]/'scripts/round4')]
import ctypes
from ctypes import wintypes
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.GetCurrentProcess.restype=wintypes.HANDLE
k.GetProcessTimes.argtypes=[wintypes.HANDLE]+[ctypes.POINTER(wintypes.FILETIME)]*4
ft=[wintypes.FILETIME() for _ in range(4)]
assert k.GetProcessTimes(k.GetCurrentProcess(),*[ctypes.byref(t) for t in ft])
birth=((ft[0].dwHighDateTime<<32)+ft[0].dwLowDateTime)/10000000-11644473600
lock=H/'supervisor-action.lock'
fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
os.write(fd,json.dumps({'pid':os.getpid(),'birth':birth}).encode());os.close(fd)
try:
 import recurring_trade_runtime as rt,parent_sale_evidence as pse
 rows=rt.public_ledger_get()
 proof=pse.verify(ROOT,rows,[H/'facts/o-bf5fce8d36aa.json'],rt.own_aliases(ROOT))
 assert proof==json.loads((H/'sale_proofs/o-bf5fce8d36aa.json').read_text())
 status=rt.status(ROOT)
 assert status['skus']['Gee21123c']['prior_sale_order']=='o-bf5fce8d36aa'
 assert not status['unresolved']
 release=json.loads((H/'PARENT_RELEASE_URGENT.json').read_text())
 mismatch=[n for n,h in release['files'].items() if hashlib.sha256((ROOT/n).read_bytes()).hexdigest()!=h]
 assert not mismatch,mismatch
 review=json.loads((H/'reviews/review-20261127T032436.json').read_text())
 run=json.loads((H/'consumer-runs/run-1795717476619442900.json').read_text())
 assert run['exit']==0 and review['events'][0]['tool_result']['reason']=='stock_held'
 jobs=json.loads(Path('C:/Users/qkrgk/AppData/Local/hermes/cron/jobs.json').read_text())
 jobs=jobs.get('jobs',[]) if isinstance(jobs,dict) else jobs
 jobs=[{key:j.get(key) for key in ('id','enabled','state','deliver','failure_deliver','last_status','last_error','last_run_at','next_run_at')} for j in jobs if j.get('id') in ('b70bd19b7859','749402daf3b4')]
 with urllib.request.urlopen('https://reconstruction-hundreds-nicholas-pickup.trycloudflare.com/.well-known/agent-card.json',timeout=20) as r:
  card=json.load(r);card_http=r.status
 result={'at':datetime.datetime.now().astimezone().isoformat(),'classification':'exact_new_lot_sale_verified_and_stock_held_guard_preserved','sale_proof':proof,'fresh_public_rows':len(rows),'current_status':status,'release_hash_mismatches':mismatch,'latest_review':review,'latest_consumer_run':run,'jobs':jobs,'public_card_http':card_http,'action':'No implementation, author, payment retry, price selection, scheduler, ledger reset, URL or tunnel change. executed is tool invocation only: latest stock_held FAIL_CLOSED is not purchase success.','next_gate':'Gee21123c exact new-lot sale now verified; allow only existing market AI/native guards to decide a later authorized cycle2 at existing cadence. UNKNOWN must hold spending; supervise until08.'}
 out=H/'supervisor-receipts/receipt-20261127T0325.json'
 out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
 print(json.dumps(result,ensure_ascii=True))
finally:
 lock.unlink()
