"""One bounded exact Opus author. No live runtime operations."""
import json, pathlib, subprocess, time
here=pathlib.Path(__file__).resolve().parent
exe=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
argv=[str(exe),'-p','Read CHECKOUT_BARRIER_PARENT_SPEC.txt and implement that bounded contract now. Save code early.','--model','claude-opus-5-5','--max-turns','20','--max-budget-usd','3','--output-format','stream-json','--verbose','--permission-mode','acceptEdits','--allowedTools','Read,Write,Edit,Bash','--disallowedTools','Agent,Task,WebSearch,WebFetch']
start=time.time()
with (here/'CHECKOUT_BARRIER_AUTHOR_STREAM.jsonl').open('w',encoding='utf-8') as out, (here/'CHECKOUT_BARRIER_AUTHOR_STDERR.txt').open('w',encoding='utf-8') as err:
 p=subprocess.run(argv,cwd=here,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
(here/'CHECKOUT_BARRIER_AUTHOR_EXIT.json').write_text(json.dumps({'argv':argv,'cwd':str(here),'exit_code':p.returncode,'elapsed_seconds':time.time()-start,'requested_max_turns':20,'requested_max_budget_usd':3},indent=2),encoding='utf-8')
print('author_exit',p.returncode)
