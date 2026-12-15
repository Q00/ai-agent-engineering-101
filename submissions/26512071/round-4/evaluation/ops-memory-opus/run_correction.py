import pathlib,subprocess,json,datetime,os
repo=pathlib.Path('C:/Users/qkrgk/Projects/agent-course-round4'); d=repo/'submissions/26512071/round-4/evaluation/ops-memory-opus'
exe='C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
argv=[exe,'-p','--resume','3161006e-8cee-4d34-a56e-df27782eca11','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','22','--max-budget-usd','2.8','--output-format','stream-json','--verbose']
env=os.environ.copy();env['PYTHONIOENCODING']='utf-8';env['PYTHONUTF8']='1';env['CLAUDE_CODE_DISABLE_AUTO_MEMORY']='1'
with (d/'correction.raw.jsonl').open('w',encoding='utf-8') as out,(d/'correction.stderr.txt').open('w',encoding='utf-8') as err:
 p=subprocess.Popen(argv,cwd=repo,stdin=subprocess.PIPE,stdout=out,stderr=err,text=True,encoding='utf-8',env=env)
 (d/'correction.ownership.json').write_text(json.dumps({'pid':p.pid,'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'argv':argv}),encoding='utf-8')
 p.communicate((d/'review-fixes.txt').read_text(encoding='utf-8'))
(d/'correction.exit.json').write_text(json.dumps({'returncode':p.returncode}),encoding='utf-8')
for line in (d/'correction.raw.jsonl').read_text(encoding='utf-8').splitlines():
 try:e=json.loads(line)
 except ValueError:continue
 if e.get('type')=='result':print(json.dumps(e,ensure_ascii=False))
