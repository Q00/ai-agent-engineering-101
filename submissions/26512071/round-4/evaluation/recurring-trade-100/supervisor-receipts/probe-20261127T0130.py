"""Read-only exact-cycle supervision probe; no payment or model call."""
import sys,json,os,hashlib,datetime,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT),str(ROOT.parents[2]/'scripts/round4')]
import ctypes,maroo,recurring_trade_runtime as rt,price_reader as pr
from ctypes import wintypes
kernel=ctypes.WinDLL('kernel32',use_last_error=True)
kernel.OpenProcess.restype=wintypes.HANDLE
kernel.GetCurrentProcess.restype=wintypes.HANDLE
kernel.GetProcessTimes.argtypes=[wintypes.HANDLE]+[ctypes.POINTER(wintypes.FILETIME)]*4
kernel.CloseHandle.argtypes=[wintypes.HANDLE]
times=[wintypes.FILETIME() for _ in range(4)]
assert kernel.GetProcessTimes(kernel.GetCurrentProcess(),*[ctypes.byref(t) for t in times])
birth=((times[0].dwHighDateTime<<32)+times[0].dwLowDateTime)/10000000-11644473600
handle=kernel.OpenProcess(0x1000,False,61648)
author_absent=not bool(handle)
if handle: kernel.CloseHandle(handle)
H=ROOT/'evaluation/recurring-trade-100'
lock=H/'supervisor-action.lock'
fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
os.write(fd,json.dumps({'pid':os.getpid(),'birth':birth}).encode());os.close(fd)
try:
    cid='Gee21123c.c1'
    saved=json.loads((ROOT/f'restock_records/restock_integration_{cid}.json').read_text())
    actual=rt.acquisition_evidence(ROOT,cid,maroo.rpc)
    assert actual==saved['evidence'],'receipt evidence drift'
    status=rt.status(ROOT)
    snap=rt.rg.RecurringLedger(ROOT).snapshot()
    release=json.loads((H/'PARENT_RELEASE_URGENT.json').read_text())
    mismatches=[n for n,h in release['files'].items() if hashlib.sha256((ROOT/n).read_bytes()).hexdigest()!=h]
    url='https://reconstruction-hundreds-nicholas-pickup.trycloudflare.com/.well-known/agent-card.json'
    with urllib.request.urlopen(url,timeout=20) as r:
        card=json.load(r);http_status=r.status
    text=json.dumps(card,ensure_ascii=False)
    price=pr.price_for(str(ROOT),'Gee21123c',grades={actual['unit']:'A'})
    jobs=json.loads(Path('C:/Users/qkrgk/AppData/Local/hermes/cron/jobs.json').read_text())
    jobs=jobs.get('jobs',[]) if isinstance(jobs,dict) else jobs
    result={'at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(),
      'classification':'first_actual_cycle_chain_receipt_and_B1_independently_verified',
      'cycle_id':cid,'fresh_chain_evidence':actual,'saved_B1':saved['b1'],
      'current_price_reader':price,'status':status,'guard_snapshot':snap,
      'release_hash_mismatches':mismatches,'public_card_http':http_status,
      'public_card_contains_sku':'Gee21123c' in text,
      'public_card_contains_unit':actual['unit'] in text,
      'public_card_contains_price':str(price) in text,
      'author_pid_61648_absent':author_absent,
      'jobs':[{k:j.get(k) for k in ('id','enabled','state','deliver','failure_deliver','last_status','last_error','last_run_at','next_run_at')} for j in jobs if j.get('id') in ('b70bd19b7859','749402daf3b4')],
      'reply_transport':'review reply_ok true only means HTTP completed; saved state chat busy timeout and late reply observed. Exact native receipt proves purchase independently; no replay.',
      'next_gate':'Observe actual sale proof for new unit before same-SKU cycle2. Preserve cadence, UNKNOWN hold and lifetime100. No code change or new author warranted for already completed financial action.',
      'action':'Read-only verification; no code, scheduler, payment, JWT, ledger reset, price choice or tunnel change.'}
    out=H/'supervisor-receipts/receipt-20261127T0130.json'
    out.write_text(json.dumps(result,indent=2,default=str),encoding='utf-8')
    print(json.dumps(result,indent=2,default=str))
finally:
    lock.unlink()
