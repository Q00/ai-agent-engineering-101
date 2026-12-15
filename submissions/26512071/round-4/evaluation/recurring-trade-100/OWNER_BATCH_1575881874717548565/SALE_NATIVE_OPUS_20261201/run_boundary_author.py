import subprocess, pathlib, json, time, hashlib, os
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[3]
# Explicit native cwd; no repository mutations by orchestrator.
cmd=['C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe','-p', (HERE/'BOUNDARY_FIX_BRIEF.txt').read_text(encoding='utf-8'), '--model','claude-opus-5-5','--max-turns','20','--max-budget-usd','3','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Edit,Write,Bash,Glob,Grep','--disallowedTools','Agent,Task']
before={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [HERE/'sale_native.py', HERE.parent/'decision_transport_launch.py', HERE.parent/'hold_maintenance.py']}
(HERE/'BOUNDARY_AUTHOR_BEFORE.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
t=time.time()
with (HERE/'BOUNDARY_AUTHOR_STREAM.jsonl').open('w',encoding='utf-8') as out,(HERE/'BOUNDARY_AUTHOR_STDERR.txt').open('w',encoding='utf-8') as err:
 p=subprocess.run(cmd,cwd=str(ROOT),stdout=out,stderr=err,env=dict(os.environ,PYTHONIOENCODING='utf-8'),shell=False)
res={'exit_code':p.returncode,'started_at':t,'finished_at':time.time(),'model_requested':'claude-opus-5-5','max_turns':20,'max_budget_usd':3,'cwd':str(ROOT)}
(HERE/'BOUNDARY_AUTHOR_EXIT.json').write_text(json.dumps(res,indent=2),encoding='utf-8')
print(json.dumps(res))
