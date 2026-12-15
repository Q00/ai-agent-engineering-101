from pathlib import Path
import subprocess,os,json,time,psutil
T=Path(__file__).resolve().parent
prior=json.loads((T/'BRIDGE_OWNERSHIP.json').read_text()); assert not psutil.pid_exists(prior['pid']) or psutil.Process(prior['pid']).create_time()!=prior['birth']
args=[prior['argv'][0],'-p','Read BRIDGE_FINISH.md and implement the missing exact consumer bridge immediately. No more broad discovery. Execute tests and hash manifest.','--resume','526a11c6-f57c-459d-9c6c-79c02808a5b0','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','8','--max-budget-usd','2','--output-format','stream-json','--verbose']
env=dict(os.environ);env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
for k in list(env):
 if k.upper() in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__'):env.pop(k)
with (T/'bridge_finish.stream.jsonl').open('x',encoding='utf-8') as out,(T/'bridge_finish.stderr.log').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(args,cwd=T,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err);birth=psutil.Process(p.pid).create_time()
 (T/'BRIDGE_FINISH_OWNERSHIP.json').write_text(json.dumps({'pid':p.pid,'birth':birth,'argv':args,'consumer':'same subagent consumes final actual results'},indent=2))
 try:p.wait(timeout=420);timed=False
 except subprocess.TimeoutExpired:
  assert psutil.Process(p.pid).create_time()==birth
  subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True);p.wait(timeout=30);timed=True
receipt={'returncode':p.returncode,'timed_out':timed,'finished_at':time.time()};(T/'BRIDGE_FINISH_EXIT.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
for l in (T/'bridge_finish.stream.jsonl').read_text(encoding='utf-8').splitlines():
 try:x=json.loads(l)
 except ValueError:continue
 if x.get('type')=='result':print(json.dumps({k:x.get(k) for k in ['subtype','is_error','num_turns','total_cost_usd','result','modelUsage']},ensure_ascii=True))
