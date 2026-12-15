"""Task-local bounded author; no trading or scheduler effects."""
import os,json,time,pathlib,subprocess,datetime,psutil,hashlib,sqlite3,decimal
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
PREFIX='SUPERVISOR_REPAIR_20261201T0034'
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
owner={'owner_id':PREFIX,'pid':os.getpid(),'birth':psutil.Process().create_time()}
try:
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL)
except FileExistsError:
    print('BLOCKED: existing transition lock; not stolen',flush=True)
    raise SystemExit(2)
with os.fdopen(fd,'w') as f:
    json.dump(owner,f); f.flush(); os.fsync(f.fileno())
try:
    others=[]
    for p in psutil.process_iter(['pid','name','cmdline','cwd','create_time']):
        try:
            a=p.info
            if a['name'].lower()=='claude.exe' and a['cwd'] and str(D).lower() in a['cwd'].lower():
                others.append({'pid':a['pid'],'birth':a['create_time'],'cwd':a['cwd']})
        except (psutil.NoSuchProcess,psutil.AccessDenied): pass
    if others:
        (D/(PREFIX+'_BLOCKED.json')).write_text(json.dumps({'authors':others}),encoding='utf-8')
        raise SystemExit(3)
    exe=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
    argv=[str(exe),'-p','Read '+PREFIX+'_BRIEF.md and implement only that bounded source repair. Save code early and exact result before turn18.','--model','claude-opus-5-5','--max-turns','20','--max-budget-usd','3','--output-format','stream-json','--verbose','--permission-mode','acceptEdits','--allowedTools','Read,Write,Edit,Bash,Glob,Grep','--disallowedTools','Agent,Task,WebSearch,WebFetch']
    start=time.time()
    with (D/(PREFIX+'.stream.jsonl')).open('x',encoding='utf-8') as out,(D/(PREFIX+'.stderr.txt')).open('x',encoding='utf-8') as err:
        p=subprocess.Popen(argv,cwd=D,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
        birth=psutil.Process(p.pid).create_time()
        launch={'pid':p.pid,'birth':birth,'cwd':str(D),'parent_pid':os.getpid(),'model':'claude-opus-5-5','max_turns':20,'max_budget_usd':3,'result_path':str(D/(PREFIX+'_RESULT.json'))}
        (D/(PREFIX+'_LAUNCH.json')).write_text(json.dumps(launch,indent=2),encoding='utf-8')
        c=sqlite3.connect('file:'+str(R/'.kit/recurring_trade_100_v1.sqlite3').replace('\\','/')+'?mode=ro',uri=True)
        committed=sum(int(row[0]) for table in ('intents','batch_units') for row in c.execute('select total_wei from '+table))
        unknown=c.execute('select count(*) from intents i left join outcomes o on i.id=o.intent_id where o.intent_id is null').fetchone()[0]+c.execute("select count(*) from batch_units b left join batch_outcomes o on b.id=o.intent_id where o.intent_id is null or o.status!='confirmed'").fetchone()[0]
        c.close()
        state={'schema':'continuous-supervisor/v1','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'phase':'BOUNDED_BUY_SOURCE_REPAIR_ACTIVE','authors':[dict(launch,live=True)],'receipt_paths':[str(D/'SALE_NATIVE_OPUS_20261201/correction.exit.json'),str(D/(PREFIX+'_RESULT.json')),str(D/(PREFIX+'.stream.jsonl'))],'budget':{'original_lifetime':'100','committed_wei':str(committed),'remaining':str(decimal.Decimal(100)-decimal.Decimal(committed)/decimal.Decimal(10**18)),'unresolved':unknown,'confirmed_purchase_intents':2,'batch_purchase_intents':0,'new_paid_buys_this_tick':0,'sales_verified_this_tick':None},'reason':'Independent suites: sale corrected composition7PASS; ongoing buy33run32PASS1FAIL job template480 versus current540. Previous sale author exited max_turns. No activation with failed buy acceptance.','next_action':'Consume bounded source repair terminal receipt; independently rerun complete real-root tests and clean scheduler seam; sale still needs fresh native price and reviewed integration. No scheduler modifications in this run.','financial_action_taken':False,'production_transition_taken':False,'coordination_lock_acquired':True,'coordination_owner':owner}
        temp=D/(PREFIX+'_state.tmp');temp.write_text(json.dumps(state,indent=2),encoding='utf-8');os.replace(temp,D/'CONTINUOUS_SUPERVISOR_STATE.json')
        print(json.dumps({'launched':launch,'remaining':state['budget']['remaining']},ensure_ascii=True),flush=True)
        rc=p.wait()
    result={'exit_code':rc,'elapsed_s':time.time()-start,'model_requested':'claude-opus-5-5'}
    for line in (D/(PREFIX+'.stream.jsonl')).read_text(encoding='utf-8').splitlines():
        try: row=json.loads(line)
        except ValueError: continue
        if row.get('type')=='result':result['result']=row
    (D/(PREFIX+'_EXIT.json')).write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'author_exit':rc,'receipt':PREFIX+'_EXIT.json'}),flush=True)
finally:
    if lock.exists() and json.loads(lock.read_text())==owner:lock.unlink()
