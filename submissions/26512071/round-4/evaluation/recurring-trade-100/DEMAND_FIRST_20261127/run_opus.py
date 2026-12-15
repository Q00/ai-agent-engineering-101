from pathlib import Path
import subprocess,os,json,time,psutil
T=Path(__file__).resolve().parent
import sys,shutil
stage = 'bridge' if '--bridge' in sys.argv else ('correction' if '--correction' in sys.argv else 'opus')
if stage != 'opus':
 snap=T/('v2_before_bridge' if stage == 'bridge' else 'v1_before_correction');snap.mkdir(exist_ok=False)
 shutil.copytree(T/'candidate',snap/'candidate')
 for f in ['apply_release.py','MANIFEST.json','CHECKPOINT.json']:
  shutil.copy2(T/f,snap/f)
exe=Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
env=dict(os.environ);env.update(PYTHONIOENCODING='utf-8',PYTHONUTF8='1',CLAUDE_CODE_DISABLE_AUTO_MEMORY='1')
for k in list(env):
 if k.upper() in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__'):env.pop(k)
brief = 'CONSUMER_BRIDGE.md' if stage == 'bridge' else ('CORRECTION.md' if stage == 'correction' else 'BRIEF.md')
args=[str(exe),'-p',f'Implement only the narrow task in {brief}. Read it now. Prior saved source in candidate; no broad discovery. Checkpoint early; all writes only current task, no memory edits. All source/receipt manifests must match final bytes.','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','12','--max-budget-usd','3','--output-format','stream-json','--verbose']
with (T/(stage+'.stream.jsonl')).open('x',encoding='utf-8') as out,(T/(stage+'.stderr.log')).open('x',encoding='utf-8') as err:
 p=subprocess.Popen(args,cwd=T,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
 birth=psutil.Process(p.pid).create_time()
 (T/(stage.upper()+'_OWNERSHIP.json')).write_text(json.dumps({'pid':p.pid,'birth':birth,'argv':args,'cwd':str(T),'consumer':'same parent waits on tracked process; independent saved-source tests afterward'},indent=2))
 try: code=p.wait(timeout=540); timed=False
 except subprocess.TimeoutExpired:
  actual=psutil.Process(p.pid)
  assert actual.create_time()==birth
  subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True)
  code=p.wait(timeout=30);timed=True
receipt={'returncode':code,'timed_out':timed,'finished_at':time.time()}
(T/(stage.upper()+'_EXIT.json')).write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
for line in (T/(stage+'.stream.jsonl')).read_text(encoding='utf-8').splitlines():
 try:ev=json.loads(line)
 except ValueError:continue
 if ev.get('type')=='system' and ev.get('subtype')=='init':print(json.dumps({k:ev.get(k) for k in ('model','tools','session_id')}))
 if ev.get('type')=='result': print(json.dumps({k:ev.get(k) for k in ('subtype','is_error','num_turns','total_cost_usd','modelUsage','result')},ensure_ascii=True))
