import subprocess,pathlib,json,time,hashlib,os,sys
H=pathlib.Path(__file__).resolve().parent
R=H.parents[3]
O=H/'completion_receipts'/'hold_identity_dispatch';O.mkdir(parents=True,exist_ok=True)
exe=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def snapshot():
 paths=set(R.rglob('*.sqlite*'))|set(R.rglob('*.db'))
 old=json.loads((H/'PROTECTED_BEFORE.json').read_text())
 paths|={R/x for x in old}
 paths|=set((R/'demand_checkout_records').rglob('*'))
 return {str(p):sha(p) for p in paths if p.is_file() and '.venv' not in p.parts}
before=snapshot();(O/'orchestrator_before.json').write_text(json.dumps(before,indent=2))
cmd=[str(exe),'-p','Read the full task on stdin; execute the bounded task.','--model','claude-opus-5-5','--max-turns','18','--max-budget-usd','2','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Edit,Write,Bash,Glob,Grep','--disallowedTools','Agent,Task']
start=time.time();result={'argv':cmd,'cwd':str(R),'exe_sha256':sha(exe),'version':'2.1.306','started':start}
try:
 with (O/'author.stream.jsonl').open('w',encoding='utf-8') as out,(O/'author.stderr.txt').open('w',encoding='utf-8') as err:
  p=subprocess.run(cmd,input=(H/'HOLD_IDENTITY_BRIEF.txt').read_text(encoding='utf-8'),cwd=str(R),env=dict(os.environ,PYTHONIOENCODING='utf-8'),stdout=out,stderr=err,text=True,encoding='utf-8',timeout=1500)
 result['exit_code']=p.returncode
except Exception as e:result.update(error=type(e).__name__)
finally:
 after=snapshot();result.update(finished=time.time(),protected_equal=before==after,changed_protected=[k for k in before if before[k]!=after.get(k)])
 events=[]
 for line in (O/'author.stream.jsonl').read_text(encoding='utf-8').splitlines():
  try:events.append(json.loads(line))
  except:pass
 init=next((e for e in events if e.get('type')=='system' and e.get('subtype')=='init'),{})
 final=next((e for e in reversed(events) if e.get('type')=='result'),{})
 result.update(init_model=init.get('model'),tools=init.get('tools'),result=final,generated_models=sorted(set(e.get('message',{}).get('model','') for e in events if e.get('type')=='assistant')))
 (O/'orchestrator_exit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
 print(json.dumps(result,ensure_ascii=False))
