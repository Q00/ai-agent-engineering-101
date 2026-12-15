import os,json,pathlib,subprocess,time,hashlib
out=pathlib.Path(__file__).resolve().parent
root=out.parents[3]
repo=root.parents[2]
files=list(root.glob('*.py'))+list((root/'frozen').rglob('*.py'))+list((root/'tools').rglob('*.py'))+list(out.parent.glob('*.py'))+list((repo/'scripts'/'round4').glob('*.py'))+[root/'agent.json']
def hashes():
 return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}
before=hashes();(out/'PARENT_SOURCE_BEFORE.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
exe='C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
argv=[exe,'-p','Read '+str(out/'BRIEF.ko.md')+' and perform ONLY bounded readonly investigation. Save actual inventory result within first8 turns and report artifacts before turn16. NO production edits.','--model','claude-opus-5-5','--max-turns','16','--max-budget-usd','2.5','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Write,Bash,Glob,Grep','--disallowedTools','Edit,Agent,Task,WebSearch,WebFetch']
env=os.environ.copy();env['PATH']=str(repo/'.venv'/'Scripts')+os.pathsep+env.get('PATH','');env['PYTHONDONTWRITEBYTECODE']='1'
start=time.time()
with (out/'claude.stream.jsonl').open('w',encoding='utf-8') as stdout,(out/'claude.stderr.txt').open('w',encoding='utf-8') as stderr:
 result=subprocess.run(argv,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr)
after=hashes();changes={p:{'before':v,'after':after.get(p)} for p,v in before.items() if after.get(p)!=v}
receipt={'argv':argv,'cwd':str(root),'exit_code':result.returncode,'elapsed_seconds':time.time()-start,'requested_model':'claude-opus-5-5','source_changes':changes,'source_files_checked':len(before)}
(out/'PARENT_EXECUTION.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt))
