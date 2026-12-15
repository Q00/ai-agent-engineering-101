from pathlib import Path
import subprocess,time,json,shutil

D=Path(__file__).resolve().parent
root=D.parents[3]
t=time.time()
exe=Path(shutil.which('claude')).parent/'node_modules/@anthropic-ai/claude-code/bin/claude.exe'
cmd=[str(exe),'-p',(D/'BRIEF.md').read_text(encoding='utf-8'),'--model','claude-opus-5-5','--max-turns','12','--max-budget-usd','2','--output-format','stream-json','--verbose','--permission-mode','dontAsk','--allowedTools','Read,Glob,Grep,Write,Edit,Bash','--disallowedTools','Agent','--strict-mcp-config','--setting-sources','','--no-session-persistence']
with (D/'opus.stream.jsonl').open('w',encoding='utf-8') as out,(D/'opus.stderr.txt').open('w',encoding='utf-8') as err:
 p=subprocess.run(cmd,cwd=root,stdout=out,stderr=err)
receipt={'exit_code':p.returncode,'elapsed_seconds':time.time()-t,'requested_model':'claude-opus-5-5','max_turns':12,'max_budget_usd':2}
for line in (D/'opus.stream.jsonl').read_text(encoding='utf-8').splitlines():
 try:r=json.loads(line)
 except ValueError:continue
 if r.get('type')=='result':receipt['result']={k:r.get(k) for k in ['subtype','is_error','num_turns','total_cost_usd','modelUsage','result','session_id']}
(D/'EXIT.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
