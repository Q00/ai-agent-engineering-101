from pathlib import Path
import subprocess,os,json,time,psutil
T=Path(__file__).resolve().parent
prior=json.loads((T.parent/'BRIDGE_FINISH_OWNERSHIP.json').read_text())
assert not psutil.pid_exists(prior['pid']) or psutil.Process(prior['pid']).create_time()!=prior['birth']
args=[prior['argv'][0],'-p','BRIEF.md를 읽고 다음 실제 gate를 수행하라. 부모가 기존 매입 cron b70bd19b7859만 pause 및 readback 완료. 다른 scheduler는 유지. 기존 actor/checkout 가동중이니 변경하지 말 것. 모든 결과 한국어. 공식 forge 실제 증거와 테스트까지, API blocker는 정직하게 보존.','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','35','--max-budget-usd','7','--output-format','stream-json','--verbose']
env=dict(os.environ);env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
for k in list(env):
 if k.upper() in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__'):env.pop(k)
with (T/'author.stream.jsonl').open('x',encoding='utf-8') as out,(T/'author.stderr.log').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(args,cwd=T,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err);birth=psutil.Process(p.pid).create_time()
 (T/'AUTHOR_OWNERSHIP.json').write_text(json.dumps({'pid':p.pid,'birth':birth,'argv':args,'consumer':'current subagent waits and independently verifies; main parent owns release'},indent=2))
 try:p.wait(timeout=1000);timed=False
 except subprocess.TimeoutExpired:
  assert psutil.Process(p.pid).create_time()==birth
  subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True);p.wait(timeout=30);timed=True
receipt={'returncode':p.returncode,'timed_out':timed,'finished_at':time.time()};(T/'AUTHOR_EXIT.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
for l in (T/'author.stream.jsonl').read_text(encoding='utf-8').splitlines():
 try:x=json.loads(l)
 except ValueError:continue
 if x.get('type')=='result':print(json.dumps({k:x.get(k) for k in ['subtype','is_error','num_turns','total_cost_usd','result','modelUsage']},ensure_ascii=True))
