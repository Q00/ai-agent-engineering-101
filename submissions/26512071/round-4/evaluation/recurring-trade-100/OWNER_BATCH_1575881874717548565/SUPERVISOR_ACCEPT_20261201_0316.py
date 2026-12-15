from pathlib import Path
import datetime, hashlib, json, os, sqlite3, subprocess, sys
import psutil
R=Path.cwd().resolve()
D=R/'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565'
S=D/'SALE_NATIVE_OPUS_20261201'
now=datetime.datetime.now(datetime.timezone.utc)
O=D/('SUPERVISOR_VERIFICATION_'+now.strftime('%Y%m%dT%H%M%S%fZ'));O.mkdir()
owner={'owner_id':O.name,'pid':os.getpid(),'birth':psutil.Process().create_time()}
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
except FileExistsError:
    (O/'blocked.json').write_text(json.dumps({'reason':'transition lock owned elsewhere','financial_action':False}),encoding='utf8')
    print('BLOCKED: existing transition lock; no action');sys.exit(0)
os.write(fd,json.dumps(owner).encode());os.close(fd)
def hashes():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in S.glob('*.py')}
def dbread():
    p=R/'.kit/recurring_trade_100_v1.sqlite3'
    c=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
    try:
        names=[x[0] for x in c.execute("select name from sqlite_master where type='table'")]
        out={}
        for t in ['intents','outcomes','batch_units','batch_outcomes','batch_hold_receipts']:
            if t not in names:continue
            cols=[x[1]for x in c.execute('pragma table_info('+t+')')]
            k='status' if 'status'in cols else 'state' if 'state'in cols else None
            out[t]={'count':c.execute('select count(*) from '+t).fetchone()[0]}
            if k:out[t]['states']=c.execute('select '+k+',count(*) from '+t+' group by '+k).fetchall()
        return out
    finally:c.close()
try:
    before=hashes();db_before=dbread();results=[]
    modules=['test_parent_hold_http','test_hold_identity_dispatch','test_sale_native','test_sale_service','test_sale_service_slices','test_service_composition','test_parent_adapter','test_boundary_toolbox','test_boundary_ownership','test_hermes_correction']
    env=dict(os.environ);env.pop('PYTHONPATH',None);env['PYTHONNOUSERSITE']='1';env['PYTHONIOENCODING']='utf-8';env['PATH']=str(R/'.venv/Scripts')+os.pathsep+env.get('PATH','')
    for m in modules:
        if not (S/(m+'.py')).exists():continue
        cmd=[str(R/'.venv/Scripts/python.exe'),'-X','utf8','-m','unittest',m,'-v']
        with (O/(m+'.txt')).open('wb')as f:
            try:
                p=subprocess.run(cmd,cwd=S,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=90)
                results.append({'module':m,'exit':p.returncode,'receipt':str(O/(m+'.txt'))})
            except subprocess.TimeoutExpired:results.append({'module':m,'exit':'TIMEOUT','receipt':str(O/(m+'.txt'))})
    after=hashes();db_after=dbread()
    receipt={'observed_at':now.isoformat(),'owner':owner,'results':results,'sources_before':before,'sources_after':after,'source_stable':before==after,'ledger_before':db_before,'ledger_after':db_after,'ledger_projection_unchanged':db_before==db_after,'production_transition':False,'financial_action':False,'scope':'Independent offline integration verification, actual SDK and disposable fixture keys; no live payment or issuance.'}
    (O/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf8')
    statepath=D/'CONTINUOUS_SUPERVISOR_STATE.json'
    state=json.loads(statepath.read_text(encoding='utf8'))
    state['observed_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    passed=all(x['exit']==0 for x in results) and before==after
    state['phase']='OFFLINE_BOUNDARIES_VERIFIED_NOT_PRODUCTION_ACCEPTED' if passed else 'OFFLINE_INTEGRATION_REJECTED'
    state['reason']='Consumed corrected HOLD DB/HTTP candidate via independent regression execution. Financial UNKNOWN remains; fresh native price producer and production composition require separately verified acceptance.' if passed else 'Saved regression failure or concurrent source mutation; no production activation permitted.'
    state['next_action']='Inspect exact immutable verification receipts, then close remaining production composition and fresh native price handoff without releasing UNKNOWN or issuing diagnostic live JWT.'
    state['receipt_paths'].append(str(O/'receipt.json'))
    state['financial_action_taken']=False;state['production_transition_taken']=False;state['coordination_owner']=owner
    state['latest_readonly_verification']={'observed_at':state['observed_at'],'receipt':str(O/'receipt.json'),'result':state['phase']}
    statepath.write_text(json.dumps(state,indent=2),encoding='utf8')
    print(json.dumps({'receipt':str(O/'receipt.json'),'results':results,'source_stable':before==after,'ledger_projection_unchanged':db_before==db_after,'phase':state['phase']},indent=2))
finally:
    if json.loads(lock.read_text())==owner:lock.unlink()
