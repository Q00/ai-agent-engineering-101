from pathlib import Path
import subprocess,os,json,time,hashlib
import psutil
T=Path(__file__).resolve().parent
R=T.parents[2]
exe=Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
argv=[str(exe),'-p','Read attached brief. Implement and test the bounded task-local hard admission adapter and launcher now. No live actor changes or operator calls; parent executes these after independent verification. No memory writes.','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','48','--max-budget-usd','18','--output-format','stream-json','--verbose']
env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')}
env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',PYTHONUTF8='1',PYTHONNOUSERSITE='1')
protected=['market_runtime.py','recurring_trade_guard.py','recurring_trade_runtime.py','gas_budget_guard.py','customer_desk.py','forge_utf8_runtime.py','agent.json','shop_wallet.key','buyer_wallet.key']
snapshot={str(R/n):hashlib.sha256((R/n).read_bytes()).hexdigest() for n in protected if (R/n).is_file()}
for d in ['evaluation/recurring-trade-100','evaluation/one-shot-restock','checkout_records']:
 p=R/d
 if p.exists():
  for f in p.iterdir():
   if f.is_file() and f.suffix in ('.sqlite','.db','.json'):
    snapshot[str(f)]=hashlib.sha256(f.read_bytes()).hexdigest()
(T/'PARENT_FROZEN.json').write_text(json.dumps(snapshot,indent=2),encoding='utf-8')
with (T/'opus.stream.jsonl').open('x',encoding='utf-8') as out,(T/'opus.stderr.log').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(argv,cwd=R,env=env,stdin=subprocess.PIPE,stdout=out,stderr=err)
 receipt={'pid':p.pid,'birth':psutil.Process(p.pid).create_time(),'argv':argv,'cwd':str(R),'started_at':time.time(),'completion_consumer':'Hermes delegated parent; independent checks then narrow actor replace and official one-forge'}
 (T/'AUTHOR_OWNERSHIP.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 p.stdin.write((T/'BRIEF.md').read_bytes());p.stdin.close()
 try:p.wait(timeout=2400)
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
