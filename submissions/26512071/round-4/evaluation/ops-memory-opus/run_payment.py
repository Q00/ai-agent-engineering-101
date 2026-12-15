import pathlib,subprocess,json,datetime,os
repo=pathlib.Path('C:/Users/qkrgk/Projects/agent-course-round4'); d=repo/'submissions/26512071/round-4/evaluation/ops-memory-opus'
exe='C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
argv=[exe,'-p','--resume','3161006e-8cee-4d34-a56e-df27782eca11','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','low','--max-turns','6','--max-budget-usd','0.4','--output-format','stream-json','--verbose']
env=os.environ.copy();env['PYTHONIOENCODING']='utf-8';env['PYTHONUTF8']='1';env['CLAUDE_CODE_DISABLE_AUTO_MEMORY']='1'
with (d/'payment.raw.jsonl').open('w',encoding='utf-8') as out,(d/'payment.stderr.txt').open('w',encoding='utf-8') as err:
 p=subprocess.Popen(argv,cwd=repo,stdin=subprocess.PIPE,stdout=out,stderr=err,text=True,encoding='utf-8',env=env)
 (d/'payment.ownership.json').write_text(json.dumps({'pid':p.pid,'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'argv':argv}),encoding='utf-8')
 p.communicate((d/'payment-observation-fix.txt').read_text(encoding='utf-8'))
(d/'payment.exit.json').write_text(json.dumps({'returncode':p.returncode}),encoding='utf-8')
for line in (d/'payment.raw.jsonl').read_text(encoding='utf-8').splitlines():
 try:e=json.loads(line)
 except ValueError:continue
 if e.get('type')=='result':print(json.dumps(e,ensure_ascii=False))
