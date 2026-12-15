import pathlib,hashlib,json,sqlite3,subprocess,time,os
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
O=D/'GAS_PREFLIGHT_PARENT'
O.mkdir(exist_ok=False)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def snapshot():
    db=R/'.kit/recurring_trade_100_v1.sqlite3'
    c=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
    tables=[r[0] for r in c.execute("select name from sqlite_master where type='table' order by name")]
    rows={}
    for t in tables:
        data=c.execute('select * from "'+t+'"').fetchall()
        rows[t]={'count':len(data),'sha256':hashlib.sha256(repr(data).encode()).hexdigest()}
    c.close()
    paths=[R/'gas_budget_guard.py',R/'recurring_trade_guard.py',R/'tools/.deprecated/safe_restock_100@5/logic.py',D/'CONTINUOUS_BUY_APPROVAL.json',D/'CONTINUOUS_BUY_CRON_JOB.json',D/'PARENT_NEXT_WINDOW_CONTROL.json',D/'CONTINUOUS_BUY_STATE/windows/r4_1796053593/MAIN_NEXT_WINDOW_RESULT.json',D/'hold_maintenance.py',D/'PARENT_NEXT_WINDOW_RUN.py']
    paths+=list((R/'frozen').rglob('*.py')) if (R/'frozen').exists() else []
    return {'tables':rows,'protected':{str(p):sha(p) for p in paths if p.is_file()},'db_file_sha256':sha(db)}
(O/'before.json').write_text(json.dumps(snapshot(),indent=2))
for n in ('owner_batch.py','native_transport.py'):
    (O/(n+'.before')).write_bytes((D/n).read_bytes())
exe='C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
argv=[exe,'-p','Read GAS_PREFLIGHT_BRIEF.md. Implement this ONE narrow stage now. Save source by turn8. Batch read/actions efficiently. No actual financial or deployment operations.','--model','claude-opus-5-5','--max-turns','14','--max-budget-usd','2.5','--output-format','stream-json','--verbose','--permission-mode','acceptEdits','--allowedTools','Read,Write,Edit,Bash,Glob,Grep','--disallowedTools','Agent,Task,WebSearch,WebFetch']
(O/'launch.json').write_text(json.dumps({'argv':argv,'cwd':str(D)},indent=2))
with (O/'stream.jsonl').open('x',encoding='utf-8') as out,(O/'stderr.txt').open('x',encoding='utf-8') as err:
    p=subprocess.Popen(argv,cwd=D,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
    print(json.dumps({'pid':p.pid,'model':'claude-opus-5-5','max_turns':14,'budget':2.5}),flush=True)
    rc=p.wait()
results=[]
for line in (O/'stream.jsonl').read_text(encoding='utf-8').splitlines():
    try: e=json.loads(line)
    except ValueError: continue
    if e.get('type')=='result':results.append(e)
(O/'exit.json').write_text(json.dumps({'exit_code':rc,'results':results},indent=2),encoding='utf-8')
(O/'after.json').write_text(json.dumps(snapshot(),indent=2))
print(json.dumps({'exit_code':rc,'receipt':str(O/'exit.json')}),flush=True)
