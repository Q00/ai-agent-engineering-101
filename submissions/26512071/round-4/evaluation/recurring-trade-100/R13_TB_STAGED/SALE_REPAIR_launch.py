import json, pathlib, subprocess, time, os
here=pathlib.Path(__file__).resolve().parent
root=here.parents[2]
exe=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
argv=[str(exe),'-p','Read evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_REPAIR_OPUS_BRIEF.txt and IMPLEMENT immediately. Save source early; focused native SDK/HTTP execution and parent deployment commands required.','--model','claude-opus-5-5','--max-turns','24','--max-budget-usd','4','--output-format','stream-json','--verbose','--permission-mode','acceptEdits','--allowedTools','Read,Write,Edit,Bash','--disallowedTools','Agent,Task,WebSearch,WebFetch']
start=time.time()
env=os.environ.copy()
env['PATH']=str(root/'.venv'/'Scripts')+os.pathsep+env.get('PATH','')
with (here/'SALE_REPAIR_OPUS.stream.jsonl').open('w',encoding='utf-8') as out, (here/'SALE_REPAIR_OPUS.stderr.txt').open('w',encoding='utf-8') as err:
 p=subprocess.run(argv,cwd=root,stdin=subprocess.DEVNULL,stdout=out,stderr=err,env=env)
receipt={'argv':argv,'cwd':str(root),'exit_code':p.returncode,'elapsed_seconds':time.time()-start,'requested_max_turns':24,'requested_max_budget_usd':4}
(here/'SALE_REPAIR_OPUS.exit.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(receipt))
