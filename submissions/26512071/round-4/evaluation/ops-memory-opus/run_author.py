import pathlib, subprocess, json, hashlib, datetime, os
repo=pathlib.Path('C:/Users/qkrgk/Projects/agent-course-round4')
d=repo/'submissions/26512071/round-4/evaluation/ops-memory-opus'
exe=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
argv=[str(exe),'-p','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','35','--max-budget-usd','5','--output-format','stream-json','--verbose']
env=os.environ.copy(); env['PYTHONIOENCODING']='utf-8'; env['PYTHONUTF8']='1'; env['CLAUDE_CODE_DISABLE_AUTO_MEMORY']='1'
with (d/'implement.raw.jsonl').open('w',encoding='utf-8') as out,(d/'implement.stderr.txt').open('w',encoding='utf-8') as err:
 p=subprocess.Popen(argv,cwd=repo,stdin=subprocess.PIPE,stdout=out,stderr=err,text=True,encoding='utf-8',env=env)
 (d/'ownership.json').write_text(json.dumps({'pid':p.pid,'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'exe':str(exe),'exe_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'argv':argv},indent=2),encoding='utf-8')
 p.communicate((d/'brief.txt').read_text(encoding='utf-8'))
(d/'implement.exit.json').write_text(json.dumps({'returncode':p.returncode,'finished_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}),encoding='utf-8')
print('exit',p.returncode)
for line in (d/'implement.raw.jsonl').read_text(encoding='utf-8').splitlines():
 try: e=json.loads(line)
 except ValueError: continue
 if e.get('type')=='result': print(json.dumps(e,ensure_ascii=False))
