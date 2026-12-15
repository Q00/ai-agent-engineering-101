from pathlib import Path
import subprocess,os,json,time,psutil
T=Path(__file__).resolve().parent;R=T.parents[2]
exe=Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
argv=[str(exe),'-p','Execute attached narrow correction now. Preserve prior cap failure; no broad discovery, no live actor changes or operator calls. Save corrected files and real test receipts, then RESULT and PARENT_COMMANDS.','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','16','--max-budget-usd','4','--output-format','stream-json','--verbose']
env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')};env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',PYTHONUTF8='1',PYTHONNOUSERSITE='1')
with (T/'correction.stream.jsonl').open('x',encoding='utf-8') as out,(T/'correction.stderr.log').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(argv,cwd=R,env=env,stdin=subprocess.PIPE,stdout=out,stderr=err)
 rec={'pid':p.pid,'birth':psutil.Process(p.pid).create_time(),'argv':argv,'cwd':str(R),'started_at':time.time(),'completion_consumer':'Hermes parent independent verification and authorized one-forge'}
 (T/'CORRECTION_OWNERSHIP.json').write_text(json.dumps(rec,indent=2),encoding='utf-8');p.stdin.write((T/'CORRECTION_BRIEF.md').read_bytes());p.stdin.close()
 try:p.wait(timeout=1200)
 except subprocess.TimeoutExpired:
  rec['timeout']=True
  proc=psutil.Process(p.pid)
  if proc.create_time()==rec['birth']:
   for c in proc.children(recursive=True):c.terminate()
   proc.terminate()
  p.wait(timeout=30)
 rec.update(returncode=p.returncode,ended_at=time.time());(T/'CORRECTION_EXIT.json').write_text(json.dumps(rec,indent=2),encoding='utf-8');print(json.dumps({'returncode':p.returncode}))
