import subprocess, pathlib, json, time, os, hashlib
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[3]
EXE=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
MODEL='claude-opus-5-5'
args=[str(EXE),'-p',(HERE/'SERVICE_IMPLEMENT_BRIEF.txt').read_text(encoding='utf-8'),'--model',MODEL,'--max-turns','30','--max-budget-usd','3','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Edit,Write,Bash,Glob,Grep','--disallowedTools','Agent,Task']
assert EXE.is_file() and args[args.index('--model')+1]==MODEL and args[args.index('--max-turns')+1]=='30' and args[args.index('--max-budget-usd')+1]=='3'
protected=[p for p in ROOT.rglob('*.py') if '.venv' not in p.parts and 'evaluation' not in p.relative_to(ROOT).parts]+[HERE.parent/'hold_maintenance.py',HERE.parent/'price_reader.py',HERE.parent/'decision_transport_launch.py']
before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in protected if p.is_file()}
(HERE/'SERVICE_PROTECTED_BEFORE.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
launch={'argv':args,'cwd':str(ROOT),'shell':False,'launcher':'native exe bypasses CMD argument expansion','model':MODEL,'max_turns':30,'max_budget_usd':3,'executable_sha256':hashlib.sha256(EXE.read_bytes()).hexdigest()}
(HERE/'SERVICE_LAUNCH.json').write_text(json.dumps(launch,indent=2),encoding='utf-8')
env=dict(os.environ,PYTHONIOENCODING='utf-8',ANTHROPIC_MAX_RETRIES='0')
t=time.time(); observed=None; result=None; mismatch=False; tool_before_init=False
with (HERE/'SERVICE_AUTHOR_STREAM.jsonl').open('w',encoding='utf-8') as out,(HERE/'SERVICE_AUTHOR_STDERR.txt').open('w',encoding='utf-8') as err:
    p=subprocess.Popen(args,cwd=str(ROOT),stdout=subprocess.PIPE,stderr=err,text=True,encoding='utf-8',errors='replace',env=env,shell=False)
    for line in p.stdout:
        out.write(line);out.flush()
        try:e=json.loads(line)
        except ValueError:continue
        if e.get('type')=='system' and e.get('subtype')=='init':
            observed=e.get('model')
            (HERE/'SERVICE_INIT_VERIFIED.json').write_text(json.dumps({'pid':p.pid,'model':observed,'matches':observed==MODEL,'argv_model':MODEL,'max_turns':30,'budget':3}),encoding='utf-8')
            print('INIT_MODEL',observed,flush=True)
            if observed!=MODEL:mismatch=True;p.kill();break
        if e.get('type')=='assistant' and observed!=MODEL:
            tool_before_init=True;p.kill();break
        if e.get('type')=='result':result={k:e.get(k) for k in ['subtype','is_error','num_turns','total_cost_usd','modelUsage','result','session_id']}
    rc=p.wait()
after={k:hashlib.sha256(pathlib.Path(k).read_bytes()).hexdigest() if pathlib.Path(k).is_file() else None for k in before}
receipt={'exit_code':rc,'elapsed_seconds':time.time()-t,'requested_model':MODEL,'observed_init_model':observed,'model_mismatch':mismatch,'event_before_init':tool_before_init,'max_turns':30,'max_budget_usd':3,'result':result,'protected_drift':[k for k in before if before[k]!=after[k]]}
(HERE/'SERVICE_AUTHOR_EXIT.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({k:v for k,v in receipt.items() if k!='result'},ensure_ascii=False),flush=True)
if result:print(json.dumps({k:v for k,v in result.items() if k!='result'},ensure_ascii=False),flush=True)
