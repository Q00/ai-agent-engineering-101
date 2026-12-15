from pathlib import Path
import subprocess,os,json,time
import psutil
T=Path(__file__).resolve().parent
R=T.parents[2]
exe=Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
argv=[str(exe),'-p','Read the attached bounded continuation brief; execute it now. First checkpoint, then substantive owned implementation and actual offline tests. No memory writes.','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','48','--max-budget-usd','14','--output-format','stream-json','--verbose']
env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')}
env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',PYTHONUTF8='1',PYTHONNOUSERSITE='1')
with (T/'opus.stream.jsonl').open('x',encoding='utf-8') as out,(T/'opus.stderr.log').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(argv,cwd=R,env=env,stdin=subprocess.PIPE,stdout=out,stderr=err)
 receipt={'pid':p.pid,'birth':psutil.Process(p.pid).create_time(),'argv':argv,'cwd':str(R),'started_at':time.time(),'completion_consumer':'Hermes delegated parent; independent acceptance required'}
 (T/'AUTHOR_OWNERSHIP.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 p.stdin.write((T/'BRIEF.md').read_bytes());p.stdin.close()
 try: p.wait(timeout=2400)
 except subprocess.TimeoutExpired:
  receipt['timeout']=True
  proc=psutil.Process(p.pid)
  if proc.create_time()==receipt['birth']:
   for c in proc.children(recursive=True):c.terminate()
   proc.terminate()
  p.wait(timeout=30)
 receipt.update(returncode=p.returncode,ended_at=time.time())
 (T/'AUTHOR_EXIT.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 print(json.dumps({'returncode':p.returncode,'receipt':str(T/'AUTHOR_EXIT.json')}))
