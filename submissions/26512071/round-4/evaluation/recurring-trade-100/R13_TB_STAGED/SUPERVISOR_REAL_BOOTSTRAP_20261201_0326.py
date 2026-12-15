from pathlib import Path
import os, json, time, subprocess, hashlib, sys, sqlite3
import psutil
from decimal import Decimal
R=Path.cwd().resolve(); D=R/'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565'
B=D/'BOOTSTRAP_SEAM_20261201_0318'; H=D/'SALE_NATIVE_OPUS_20261201'
O=D/'REAL_BOOTSTRAP_ACCEPTANCE_20261201_0328'; O.mkdir(exist_ok=False)
owner={'owner_id':O.name,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY); os.write(fd,json.dumps(owner).encode());os.close(fd)
child=None
try:
    for p in psutil.process_iter(['pid','name']):
        try:
            if (p.info['name'] or '').lower()=='claude.exe' and Path(p.cwd()).resolve()==R:
                raise RuntimeError('task_owned_author_alive')
        except psutil.Error: pass
    before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [B/'bootstrap_candidate.py',B/'test_bootstrap_candidate.py',H/'sale_service.py',H/'sale_native.py',H/'candidate_hold_maintenance.py',D/'hold_maintenance.py',D/'PARENT_HOLD_LAUNCH.py']}
    db=R/'.kit/recurring_trade_100_v1.sqlite3'
    con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True); con.execute('PRAGMA query_only=ON')
    projection={t:con.execute('SELECT * FROM '+t).fetchall() for t in ['authority','intents','outcomes','batch_units','batch_outcomes','batch_tx_intents','batch_hold_receipts']}
    names={x[0] for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    tabs=[t for t in ('intents','amend_intents','batch_units') if t in names]
    spent=sum(int(x[0]) for t in tabs for x in con.execute('SELECT total_wei FROM '+t))
    pairs=[('intents','outcomes'),('amend_intents','amend_outcomes'),('batch_units','batch_outcomes')]
    unresolved=sum(con.execute(f"SELECT count(*) FROM {i} x WHERE NOT EXISTS(SELECT 1 FROM {o} y WHERE y.intent_id=x.id AND y.status='confirmed')").fetchone()[0] for i,o in pairs if i in names)
    budget={'committed_wei':spent,'remaining_wei':100*10**18-spent,'unresolved':unresolved};con.close()
    budget['remaining']=str(Decimal(budget['remaining_wei'])/Decimal(10**18))
    budget['confirmed_purchase_intents']=len(projection['outcomes'])
    budget['confirmed_batch_purchases']=sum(x[1]=='confirmed' for x in projection['batch_outcomes'])
    budget['new_paid_buys_this_tick']=0;budget['sales_verified_this_tick']=None
    private_projection_hash=hashlib.sha256(json.dumps(projection,default=str,sort_keys=True).encode()).hexdigest()
    env=dict(os.environ);env.pop('PYTHONPATH',None);env['PYTHONNOUSERSITE']='1';env['PYTHONIOENCODING']='utf-8'
    cmd=[str(R/'.venv/Scripts/python.exe'),'-E','-s',str(B/'test_bootstrap_candidate.py')]
    t=subprocess.run(cmd,cwd=R,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',timeout=90)
    (O/'PARENT_TEST.txt').write_text(t.stdout,encoding='utf8')
    after={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in before}
    passed=t.returncode==0 and 'Ran 12 tests' in t.stdout and '\nOK\n' in t.stdout and before==after
    receipt={'observed_at':time.time(),'author_pid_7280_birth_mismatch_reused':True,'prior_exit':json.loads((B/'EXIT.json').read_text()),'independent_tests':{'exit':t.returncode,'passed':passed,'log':str(O/'PARENT_TEST.txt')},'sources_before':before,'sources_after':after,'ledger_projection_sha256':private_projection_hash,'budget':budget,'production_ready':False,'remaining_gate':'Actual original SDK cmd_run and real Mind through bootstrap to served app and HTTP-native issuer not tested; old author used cmd_run/Mind doubles. Root launch still installs old HMC. No live transition accepted.'}
    (O/'PARENT_RECEIPT.json').write_text(json.dumps(receipt,indent=2),encoding='utf8')
    if not passed:raise RuntimeError('independent_fixture_test_failed_no_repeated_generation')
    brief=f'''Exact Claude Opus 5.5, no fallback, max20 turns/$3. Narrow SOURCE-ONLY real bootstrap acceptance stage. Root {R}. Read {D/'CONTINUOUS_OPERATIONS.md'}, {B/'RESULT.json'}, {O/'PARENT_RECEIPT.json'}. Previous exact Opus candidate completed exit0; parent independently reran12 tests green with unchanged bytes. Do NOT regenerate/review that candidate broadly.
Exclusive writes ONLY under {O}; existing candidate and root sources are read-only. Do not touch production, approvals, keys, wallets, DB, tools, cron, source manifests, current actor/tunnel, or git. No joins, market/provider requests, live CLI/start, payment/signature, external network. No Agent/Task. Can use ephemeral fixture signer and loopback fixture HTTP only. Project interpreter {R/'.venv/Scripts/python.exe'} with clean PYTHONPATH.
Precise remaining acceptance gap: {B/'bootstrap_candidate.py'} currently tested with cmd_run stub and MindDouble. Implement an independent capability-free integration test exercising original actual agent_kit.cmd_run and actual Mind constructor through this existing bootstrap candidate. Intercept ONLY capability edges Wallet/Market/join/Signer/model/tunnel/thread/serve as needed, pin original cmd_run and Mind identities and prove they actually execute. Preserve real Toolbox, candidate HMC install and actual context/handler/app construction. Stop every real network/secret/live wallet capability before it occurs. Use isolated root copies and ephemeral fixture data, never production wallets. Exercise HTTP POST->service tool->native_sale->ephemeral SDK sign_jwt via the seam-served ASGI app where feasible, with positive exact unit/price/cert and arbitraryJWT, sameSKUheld, expiredTTL zero-signature negatives. Existing real fixtures in {H/'test_hold_identity_dispatch.py'}, {H/'probe_real_hold_admission.py'}, {H/'test_sale_service.py'} can be reused, but no editing them. Required binding: actual SDK cmd_run, actual Mind, same runtime_ref and service_signer_class. Do NOT claim existing direct issuer tests close the seam gap. Catch a concrete failing boundary before proposing changes. If a genuine candidate-only defect is found, copy bootstrap_candidate.py into your owned output and make only the minimal repair there, preserve preimage/hash and test against repaired bytes. No broader architecture or live launch, no production_ready true. If current cmd_run cannot safely be exercised, save explicit BLOCKED gate and exact source lines rather than spending remaining turns on broad redesign. Hash inputs before/after, stop on source drift. Save RESULT.json, RESULT.md, raw test log with actual coverage/NOT_TESTED and a minimal parent handoff. Need testable parent deployment wiring inputs only; do not request or create live authority. Financial UNKNOWN hold untouched. Finish within bounds.'''
    (O/'BRIEF.txt').write_text(brief,encoding='utf8')
    exe=Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
    cmd=[str(exe),'-p','Read the complete bounded task on stdin.','--model','claude-opus-5-5','--max-turns','20','--max-budget-usd','3','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Edit,Write,Bash,Glob,Grep','--disallowedTools','Agent,Task']
    out=(O/'author.stream.jsonl').open('w',encoding='utf8');err=(O/'author.stderr.txt').open('w',encoding='utf8')
    child=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=out,stderr=err,text=True,encoding='utf8',cwd=R,env=env)
    launch={'pid':child.pid,'birth':psutil.Process(child.pid).create_time(),'cwd':str(R),'model_requested':'claude-opus-5-5','result_path':str(O/'RESULT.json'),'started':time.time(),'scope':'source-only actual SDK bootstrap acceptance; no activation'}
    (O/'LAUNCH.json').write_text(json.dumps(launch,indent=2),encoding='utf8')
    sp=D/'CONTINUOUS_SUPERVISOR_STATE.json';s=json.loads(sp.read_text(encoding='utf8'))
    s.update(observed_at=time.time(),phase='REAL_SDK_BOOTSTRAP_ACCEPTANCE_AUTHOR_ACTIVE',authors=[launch],budget=budget,reason=receipt['remaining_gate'],next_action='Consume exact real-bootstrap acceptance receipt on PID+birth verified exit; independently rerun real seam tests; only then decide minimal deployment. UNKNOWN financial halt persists.',financial_action_taken=False,production_transition_taken=False,coordination_lock_acquired=True,coordination_owner=owner)
    s['receipt_paths'] += [str(O/'PARENT_RECEIPT.json'),str(O/'LAUNCH.json')]
    temp=sp.with_suffix('.new.json');temp.write_text(json.dumps(s,indent=2),encoding='utf8');os.replace(temp,sp)
    child.stdin.write(brief);child.stdin.close()
    print(json.dumps({'launched':launch,'receipt':str(O/'PARENT_RECEIPT.json'),'budget':budget}),flush=True)
finally:
    if lock.exists() and json.loads(lock.read_text())==owner:lock.unlink()
if child:
    try:rc=child.wait(timeout=1200)
    except subprocess.TimeoutExpired:
        child.terminate();rc=child.wait(timeout=30)
    finally:out.close();err.close()
    (O/'EXIT.json').write_text(json.dumps({'exit_code':rc,'finished':time.time(),'launch':launch},indent=2),encoding='utf8')
    print(json.dumps({'exit_code':rc,'receipt':str(O/'EXIT.json')}),flush=True)
