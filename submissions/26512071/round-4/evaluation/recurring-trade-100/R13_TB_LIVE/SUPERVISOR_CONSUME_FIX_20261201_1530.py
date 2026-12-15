"""Consume the newer side-session correction without minting authority."""
import datetime, hashlib, json, os, sqlite3, subprocess
from pathlib import Path
from decimal import Decimal
import psutil
D=Path(__file__).resolve().parent
R=D.parents[2]
S=D/'SALE_NATIVE_OPUS_20261201/SALE_ACTIVATION_OPUS_20261201'
now=datetime.datetime.now(datetime.timezone.utc); tag=now.strftime('%Y%m%dT%H%M%S%fZ')
owner={'pid':os.getpid(),'birth':psutil.Process().create_time(),'owner_id':'cron-consume-fix-'+tag}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
    print('COORDINATION_BUSY_NO_TRANSITION'); raise SystemExit(0)
with os.fdopen(fd,'w') as f: json.dump(owner,f); f.flush(); os.fsync(f.fileno())
try:
    sp=D/'CONTINUOUS_SUPERVISOR_STATE.json'; state=json.loads(sp.read_text(encoding='utf-8'))
    report=json.loads((S/'CLAUDE_CODE_FIX_RESULT_20261201.json').read_text(encoding='utf-8'))
    evidence={n:hashlib.sha256((S/n).read_bytes()).hexdigest() for n in report['sources']}
    assert evidence==report['sources'], 'CORRECTION_SOURCE_DRIFT'
    authors=[]; actors=[]
    for p in psutil.process_iter(['name','cwd','cmdline','create_time','ppid']):
        try:
            x=p.info; cwd=x['cwd'] or ''; args=x['cmdline'] or []
            if str(R).lower() not in cwd.lower(): continue
            if (x['name'] or '').lower()=='claude.exe' and '--model' in args:
                authors.append({'pid':p.pid,'birth':x['create_time'],'cwd':cwd,'model':args[args.index('--model')+1]})
            files=[a for a in args if a.endswith('.py') and 'SUPERVISOR_' not in a]
            if files: actors.append({'pid':p.pid,'birth':x['create_time'],'parent_pid':x['ppid'],'cwd':cwd,'entry_files':files})
        except (psutil.Error,OSError): pass
    run=D/('SUPERVISOR_CORRECTION_ACCEPTANCE_'+tag); run.mkdir()
    protected=[R/'.kit/recurring_trade_100_v1.sqlite3',D/'hold_maintenance.py',R/'price_reader.py']
    before={str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    tests=[]
    if not authors:
        env=dict(os.environ); env.pop('PYTHONPATH',None); env.pop('PYTHONHOME',None); env['PYTHONNOUSERSITE']='1'; env['PATH']=str(R/'.venv/Scripts')+os.pathsep+env.get('PATH','')
        for module in ['test_parent_activation_rejection','test_activation_start_positive']:
            log=run/(module+'.txt')
            with log.open('xb') as f:
                result=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-X','utf8','-m','unittest','-v',module],cwd=S,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=160)
            tests.append({'module':module,'exit_code':result.returncode,'log':str(log)})
    c=sqlite3.connect((R/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
    try:
        c.execute('BEGIN')
        committed=sum(int(x[0]) for x in c.execute('select total_wei from intents'))+sum(int(x[0]) for x in c.execute('select total_wei from batch_units'))
        confirmed=c.execute("select count(*) from outcomes where status='confirmed'").fetchone()[0]
        batch=c.execute("select count(*) from batch_outcomes where status='confirmed'").fetchone()[0]
        unresolved=c.execute("select count(*) from batch_units u left join batch_outcomes o on u.id=o.intent_id where o.status is null or o.status!='confirmed'").fetchone()[0]
    finally: c.close()
    after={str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    unchanged=before==after
    budget={'committed_wei':str(committed),'remaining_wei':str(100*10**18-committed),'remaining':str(Decimal(100)-Decimal(committed)/Decimal(10**18)),'unresolved':unresolved,'confirmed_purchase_intents':confirmed,'confirmed_batch_purchases':batch,'new_paid_buys_this_tick':confirmed+batch-state['budget'].get('confirmed_purchase_intents',confirmed)-state['budget'].get('confirmed_batch_purchases',batch),'sales_verified_this_tick':None}
    reason=('Live task-owned author: no duplicate; status only.' if authors else 'Consumed newer exact-source Claude Code correction, superseding historical four-case rejection only for these bytes. Independent suites executed in isolated project Python312; inspect exit codes. No live adoption: persistent sale authority key absent, maintenance approval must bind candidate HMC, outer start_parent end-to-end unverified, and <=600s native TTL requires an explicitly reviewed recurring sale-window lifecycle. Existing UNKNOWN remains all-stop; no reserve release or buy resume. No repeated paid author on the exhausted original request.')
    receipt={'schema':'continuous-supervisor-correction-consumption/v1','observed_at':now.isoformat(),'owner':owner,'phase':'ACTIVE_AUTHOR_NO_DUPLICATE' if authors else 'CORRECTION_INDEPENDENTLY_EXERCISED_NOT_LIVE_AUTHORIZED','correction_receipt':str(S/'CLAUDE_CODE_FIX_RESULT_20261201.json'),'source_sha256':evidence,'tests':tests,'active_authors':authors,'actors':actors,'budget':budget,'protected_unchanged':unchanged,'reason':reason,'production_transition_taken':False,'financial_action_taken':False,'provider_call_taken':False,'sales_readback_performed':False,'next_action':'Owning integrator must close actual outer start_parent fixture and authority/maintenance/recurring-window lifecycle gates without renewing forge counters or UNKNOWN. Keep original financial DB, paused buy executor and maintenance.'}
    rp=run/'receipt.json'; rp.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    state.update(observed_at=now.isoformat(),phase=receipt['phase'],active_authors=authors,authors=authors,actors=actors,budget=budget,reason=reason,next_action=receipt['next_action'],coordination_owner=owner,coordination_lock_acquired=True,financial_action_taken=False,production_transition_taken=False,latest_correction_consumption=str(rp))
    state['receipt_paths'].append(str(rp)); tmp=run/'state.tmp'; tmp.write_text(json.dumps(state,indent=2),encoding='utf-8'); os.replace(tmp,sp)
    print(json.dumps({'receipt':str(rp),'tests':tests,'budget':budget,'protected_unchanged':unchanged,'authors':authors},indent=2))
finally:
    if json.loads(lock.read_text())==owner: lock.unlink()
