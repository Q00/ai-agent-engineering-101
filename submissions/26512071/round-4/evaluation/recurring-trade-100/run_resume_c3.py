import os, pathlib, subprocess, json, datetime, hashlib
r=pathlib.Path(__file__).resolve().parents[2]
e=r/'evaluation/recurring-trade-100'
exe=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
files=['recurring_trade_runtime.py','market_runtime.py','recurring_trade_guard.py','restock_price_integration.py','tools/safe_restock_100/logic.py','tools/safe_restock_100/permission.yml','evaluation/recurring-trade-100/test_c2_vertical.py']
snap=e/'resume-c3-before';snap.mkdir(exist_ok=False)
manifest={}
for n in files:
 b=(r/n).read_bytes();dest=snap/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b);manifest[n]=hashlib.sha256(b).hexdigest()
(snap/'hashes.json').write_text(json.dumps(manifest,indent=2))
argv=[str(exe),'-p','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','12','--max-budget-usd','2.5','--output-format','stream-json','--verbose']
env=os.environ.copy();env.update(PYTHONIOENCODING='utf-8',PYTHONUTF8='1',CLAUDE_CODE_DISABLE_AUTO_MEMORY='1')
with (e/'claude-c3.stream.jsonl').open('x',encoding='utf-8') as out,(e/'claude-c3.stderr.log').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(argv,cwd=r,stdin=subprocess.PIPE,stdout=out,stderr=err,text=True,encoding='utf-8',env=env)
 (e/'C3_OWNERSHIP.json').write_text(json.dumps({'pid':p.pid,'started_at':datetime.datetime.now().astimezone().isoformat(),'argv':argv,'consumer':'foreground parent run_resume_c3, bounded 240sec; no callback'},indent=2))
 try:
  p.communicate((e/'RESUME-C3-BRIEF.md').read_text(),timeout=240)
  timed=False
 except subprocess.TimeoutExpired:
  # Only this exact owned CLI and its process tree. No name-based termination.
  subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True)
  p.wait(timeout=15);timed=True
rec={'returncode':p.returncode,'timeout':timed,'finished_at':datetime.datetime.now().astimezone().isoformat()}
(e/'C3_EXIT.json').write_text(json.dumps(rec,indent=2))
print(json.dumps(rec))
for line in (e/'claude-c3.stream.jsonl').read_text(encoding='utf-8').splitlines():
 try:x=json.loads(line)
 except ValueError:continue
 if x.get('type')=='result':print(json.dumps(x,ensure_ascii=False))
 if x.get('type')=='assistant' and x.get('error'):print(json.dumps(x,ensure_ascii=False))
