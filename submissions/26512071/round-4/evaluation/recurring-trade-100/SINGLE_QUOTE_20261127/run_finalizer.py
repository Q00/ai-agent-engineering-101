from pathlib import Path
import os,json,subprocess,psutil,time
T=Path(__file__).resolve().parent
old=json.loads((T/'AUTHOR_OWNERSHIP.json').read_text());assert not psutil.pid_exists(old['pid']) or psutil.Process(old['pid']).create_time()!=old['birth']
msg='Final reporting only. No Bash, no vendor requests/forge, no source or test edits, no memory. Read CHECK_ONLY_RECEIPT.json, RERUN_EXISTING.json, PARENT_V2_COUNTEREXAMPLES.json and write RESULT.json in this directory. Explicit REJECTED_NOT_COMPLETE: official forge1+correction1 exhausted, v2 anchor fail and _dc ignores ticket, no positive actual worker samequote; owned14 passes are NOT native acceptance. Preserve original author max-turns failure; source handoff only. Full commands are in PARENT_COMMANDS.json but parent will add absolute runnable argv supplement. Record what is and is not verified. Return Korean short final receipt, no plans. Do not regenerate manifest or modify any other file.'
a=[old['argv'][0],'-p',msg,'--resume','b58499db-bce7-4441-9d76-cbbe4a2b41bb','--model','claude-opus-5-5','--tools','Read,Write','--allowedTools','Read,Write','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','low','--max-turns','5','--max-budget-usd','1','--output-format','stream-json','--verbose']
e={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')};e.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',PYTHONUTF8='1')
with (T/'finalizer.stream.jsonl').open('x',encoding='utf-8') as out,(T/'finalizer.stderr.log').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(a,cwd=T,env=e,stdin=subprocess.DEVNULL,stdout=out,stderr=err);(T/'FINALIZER_OWNERSHIP.json').write_text(json.dumps({'pid':p.pid,'birth':psutil.Process(p.pid).create_time(),'argv':a},indent=2));p.wait(timeout=240)
r={'returncode':p.returncode,'at':time.time()};(T/'FINALIZER_EXIT.json').write_text(json.dumps(r,indent=2));print(json.dumps(r))
