from pathlib import Path
import subprocess,os,json,time,psutil
T=Path(__file__).resolve().parent
prior=T.parent/'DEMAND_FIRST_20261127/NEXT_GATE_20261127_114135/AUTHOR_OWNERSHIP.json'
cli=json.loads(prior.read_text())['argv'][0]
args=[cli,'-p','Read BRIEF.md and execute. Save early checkpoint and commands, then implement and test to completion; do not return only a plan. Exact assigned model, business authorship restrictions, no memory edits.','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','58','--max-budget-usd','9','--output-format','stream-json','--verbose']
env=dict(os.environ);env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
for k in list(env):
 if k.upper() in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__'):env.pop(k)
(T/'CHECKPOINT_PARENT.json').write_text(json.dumps({'state':'starting_owned_author','consumer':'this subagent independently verifies; upstream parent owns activation','at':time.time(),'no_real_finance':True},indent=2))
with (T/'author.stream.jsonl').open('x',encoding='utf-8') as out,(T/'author.stderr.log').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(args,cwd=T,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err);birth=psutil.Process(p.pid).create_time()
 (T/'AUTHOR_OWNERSHIP.json').write_text(json.dumps({'pid':p.pid,'birth':birth,'argv':args,'consumer':'subagent waits and validates; parent deploys'},indent=2))
 try:p.wait(timeout=1500);timed=False
 except subprocess.TimeoutExpired:
  assert psutil.Process(p.pid).create_time()==birth
  subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True);p.wait(timeout=30);timed=True
receipt={'returncode':p.returncode,'timed_out':timed,'finished_at':time.time()};(T/'AUTHOR_EXIT.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
for l in (T/'author.stream.jsonl').read_text(encoding='utf-8').splitlines():
 try:x=json.loads(l)
 except ValueError:continue
 if x.get('type')=='result':print(json.dumps({k:x.get(k) for k in ['subtype','is_error','num_turns','total_cost_usd','result','modelUsage']},ensure_ascii=True))
