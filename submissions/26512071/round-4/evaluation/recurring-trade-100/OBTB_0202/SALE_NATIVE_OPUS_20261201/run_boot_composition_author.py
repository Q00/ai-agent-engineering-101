import pathlib, os, subprocess, hashlib, json, time, threading
H=pathlib.Path(__file__).resolve().parent
R=H.parents[3]
O=H/'completion_receipts'/'boot_composition'
O.mkdir(parents=True,exist_ok=True)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
j=json.loads((H/'SERVICE_LAUNCH.json').read_text())
exe=pathlib.Path(j['argv'][0])
assert sha(exe)==j['executable_sha256']
paths={R/'hold_maintenance.py',R/'.kit/recurring_trade_100_v1.sqlite3'}
old=json.loads((H/'PROTECTED_BEFORE.json').read_text())
paths|={R/x for x in old}
paths|={p for p in (R/'demand_checkout_records').rglob('*') if p.is_file()}
before={str(p):sha(p) for p in paths if p.is_file()}
(O/'protected_before.json').write_text(json.dumps(before,indent=2))
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME') and not k.startswith('__PYVENV')}
for k in ('TMP','TEMP','TMPDIR'):env[k]='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch'
env['PYTHONIOENCODING']='utf-8'
cmd=[str(exe),'-p','Read the full bounded task on stdin. Implement and verify it now.','--model','claude-opus-5-5','--max-turns','18','--max-budget-usd','2','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Edit,Write,Bash,Glob,Grep','--disallowedTools','Agent,Task']
rec={'argv':cmd,'cwd':str(R),'exe_sha256':sha(exe),'started':time.time(),'wall_deadline_seconds':1500}
(O/'launch.json').write_text(json.dumps(rec,indent=2))
events=[]
with (O/'author.stream.jsonl').open('w',encoding='utf-8') as out,(O/'author.stderr.txt').open('w',encoding='utf-8') as err:
 p=subprocess.Popen(cmd,cwd=R,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,encoding='utf-8')
 timer=threading.Timer(1500,p.kill);timer.start()
 p.stdin.write((H/'BOOT_COMPOSITION_BRIEF.txt').read_text(encoding='utf-8'));p.stdin.close()
 for line in p.stdout:
  out.write(line);out.flush()
  try:e=json.loads(line)
  except ValueError:continue
  events.append(e)
  if e.get('type')=='system' and e.get('subtype')=='init':
   rec['init_model']=e.get('model')
   if rec['init_model']!='claude-opus-5-5':
    rec['model_mismatch']=True;p.kill()
 rec['exit_code']=p.wait();timer.cancel()
rec['finished']=time.time()
rec['final_result']=next((e for e in reversed(events) if e.get('type')=='result'),None)
rec['generated_models']=sorted({e.get('message',{}).get('model','') for e in events if e.get('type')=='assistant'})
after={str(p):sha(p) for p in paths if p.is_file()}
rec['protected_equal']=before==after
rec['changed_protected']=[k for k in before if before[k]!=after.get(k)]
(O/'orchestrator_exit.json').write_text(json.dumps(rec,indent=2),encoding='utf-8')
f=rec['final_result'] or {}
print(json.dumps({'exit_code':rec['exit_code'],'init_model':rec.get('init_model'),'subtype':f.get('subtype'),'total_cost_usd':f.get('total_cost_usd'),'num_turns':f.get('num_turns'),'protected_equal':rec['protected_equal'],'receipt':str(O/'orchestrator_exit.json')}))
