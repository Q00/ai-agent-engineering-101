"""Preserve rejected candidate; restore exact preimage, independently exercise restored sources."""
import pathlib,json,hashlib,subprocess,os,sqlite3,difflib
D=pathlib.Path(__file__).resolve().parent;R=D.parents[2];O=D/'GAS_PREFLIGHT_PARENT';C=O/'rejected_candidate';C.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
files={}
for n in ('owner_batch.py','native_transport.py','gas_receipts.py'):
    p=D/n;(C/n).write_bytes(p.read_bytes());files[n]={'candidate_sha256':sha(p),'candidate_path':str(C/n)}
    if n!='gas_receipts.py':
        old=O/(n+'.before'); files[n]['before_sha256']=sha(old)
        (C/(n+'.diff')).write_text(''.join(difflib.unified_diff(old.read_text().splitlines(True),p.read_text().splitlines(True),fromfile=n+'.before',tofile=n+'.candidate')),encoding='utf-8')
        p.write_bytes(old.read_bytes());files[n]['current_sha256']=sha(p)
    else:
        p.unlink();files[n]['current_exists']=False
py=R/'.venv/Scripts/python.exe';env=dict(os.environ);env['PATH']=str(py.parent)+os.pathsep+env.get('PATH','')
runs=[]
for label,mods in [('restored_regression45',['test_owner_batch','test_hold_run_approved_sdk']),('restored_exact10',['test_guard_rejected_exact_boundary'])]:
    args=[str(py),'-m','unittest',*mods,'-v'];p=subprocess.run(args,cwd=D,env=env,text=True,capture_output=True)
    (O/(label+'.stdout.txt')).write_text(p.stdout,encoding='utf-8');(O/(label+'.stderr.txt')).write_text(p.stderr,encoding='utf-8')
    runs.append({'label':label,'argv':args,'cwd':str(D),'exit_code':p.returncode})
before=json.loads((O/'before.json').read_text());db=R/'.kit/recurring_trade_100_v1.sqlite3';c=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
tables={}
for t in before['tables']:
    data=c.execute('select * from "'+t+'"').fetchall();tables[t]={'count':len(data),'sha256':hashlib.sha256(repr(data).encode()).hexdigest()}
unknown_rows=c.execute("select id,status,signed_hash,total_wei,max_gas_wei from batch_units where quote_id='q-345dbe2c10622bae'").fetchall();c.close()
proof={'tables_unchanged':tables==before['tables'],'db_file_sha256_unchanged':sha(db)==before['db_file_sha256'],'protected_hashes_unchanged':all(sha(pathlib.Path(p))==h for p,h in before['protected'].items()),'unknown_rows':unknown_rows}
source_manifest={'candidate':files,'candidate_hold_sources':['owner_batch.py','native_transport.py','gas_receipts.py'],'current_hold_sources':['owner_batch.py','native_transport.py'],'activation_pins_updated':False,'deployed':False,'candidate_accepted':False,'restored':True}
(D/'GAS_PREFLIGHT_SOURCE_MANIFEST.json').write_text(json.dumps(source_manifest,indent=2))
(O/'final_verification.json').write_text(json.dumps({'state':proof,'runs':runs,'source_manifest':source_manifest},indent=2))
print(json.dumps({'state':proof,'runs':runs,'files':files},indent=2))
