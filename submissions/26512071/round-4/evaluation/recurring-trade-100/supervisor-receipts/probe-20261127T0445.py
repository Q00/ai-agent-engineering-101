"""Task-local read-only supervisor receipt; no execution or financial admission."""
import os, sys, json, time, hashlib, datetime, subprocess, importlib.util
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parents[3]
H=ROOT/'evaluation/recurring-trade-100'
lock=H/'supervisor-action.lock'
owner={'pid':os.getpid(),'birth':psutil.Process().create_time()}
try:
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
    print('Existing supervisor lease; no action admitted.')
    sys.exit(0)
os.write(fd,json.dumps(owner).encode()); os.close(fd)
try:
    spec=importlib.util.spec_from_file_location('consumer',H/'RECURRING_CONSUMER.py')
    consumer=importlib.util.module_from_spec(spec); spec.loader.exec_module(consumer)
    env=consumer.child_env()
    run=subprocess.run([str(ROOT/'.venv/Scripts/python.exe'),str(ROOT/'recurring_trade_runtime.py'),'status','--root',str(ROOT)],cwd=ROOT,env=env,capture_output=True,text=True,timeout=60)
    status=json.loads(run.stdout) if run.returncode==0 else None
    stage=json.loads((H/'ACTIVE_STAGE.json').read_text())
    release=json.loads((H/'PARENT_RELEASE_URGENT.json').read_text())
    mismatches=[n for n,h in release['files'].items() if hashlib.sha256((ROOT/n).read_bytes()).hexdigest()!=h]
    author=stage['author']; author_alive=psutil.pid_exists(author['pid']) and abs(psutil.Process(author['pid']).create_time()-author['created'])<0.01
    live=[]
    for p in psutil.process_iter(['pid','name','cmdline','create_time']):
        try:
            cmd=p.info.get('cmdline') or []
            if 'claude' in (p.info.get('name') or '').lower() and 'claude-opus-5-5' in cmd:
                live.append({'pid':p.pid,'created':p.info['create_time']})
        except (psutil.NoSuchProcess,psutil.AccessDenied): pass
    generation=json.loads((ROOT/'evaluation/ai-led-design-claude/generation.json').read_text())
    identities=[]
    for pid in (65312,51876):
        try:
            p=psutil.Process(pid); identities.append({'pid':pid,'created':p.create_time(),'name':p.name()})
        except psutil.NoSuchProcess: identities.append({'pid':pid,'alive':False})
    jobs=json.loads(Path('C:/Users/qkrgk/AppData/Local/hermes/cron/jobs.json').read_text())
    jobs=jobs.get('jobs',[]) if isinstance(jobs,dict) else jobs
    jobs=[{k:j.get(k) for k in ('id','enabled','state','deliver','failure_deliver','last_status','last_error','last_run_at')} for j in jobs if j.get('id') in ('b70bd19b7859','749402daf3b4')]
    reviews=sorted((H/'reviews').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
    cruns=sorted((H/'consumer-runs').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
    replies=[]
    for line in (ROOT/'logs/react.jsonl').read_text(encoding='utf-8').splitlines()[-150:]:
        try: row=json.loads(line)
        except ValueError: continue
        if row.get('action')=='reply' and row.get('ts',0)>=1795722234: replies.append(row)
    review=json.loads(reviews[0].read_text()); latest=json.loads(cruns[0].read_text())
    healthy=run.returncode==0 and not mismatches and not status.get('unresolved') and latest.get('exit')==0
    result={'at':datetime.datetime.now().astimezone().isoformat(),'classification':'healthy_legitimate_market_decline_no_new_defect' if healthy and review.get('outcome')=='model_declined' else 'inspection_required','review_path':str(reviews[0].relative_to(ROOT)),'review':review,'consumer_run':latest,'replies':replies,'status_parent_interpreter':sys.executable,'status_exit':run.returncode,'current_status':status,'release_hash_mismatches':mismatches,'exact_old_author_alive':author_alive,'live_exact_authors':live,'process_identities':identities,'jobs':jobs,'action':'Receipt only; no author, code, scheduler, price, payment, ledger or URL/tunnel change. Legitimate model decline is not a missing reply or failed settlement.','next_gate':'Existing authorized market/native review at unchanged cadence; unresolved/UNKNOWN requires hold and exact reconciliation only; no new engineering without concrete defect, cutoff08KST.'}
    out=H/'supervisor-receipts/receipt-20261127T0445.json'
    out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True))
finally:
    if json.loads(lock.read_text())==owner: lock.unlink()
