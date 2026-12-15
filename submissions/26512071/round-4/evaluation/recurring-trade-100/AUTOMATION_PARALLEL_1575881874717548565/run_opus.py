import subprocess, pathlib, time, json, os
s=pathlib.Path(__file__).resolve().parent
exe=r'C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
a=[exe,'-p','--model','claude-opus-5-5','--max-turns','18','--max-budget-usd','3.5','--effort','medium','--output-format','stream-json','--verbose','--tools','Read,Edit,Write,Bash','--allowedTools','Read,Edit,Write,Bash','--permission-mode','acceptEdits','--setting-sources','']
env=dict(os.environ);env['PYTHONDONTWRITEBYTECODE']='1'
start=time.time()
with (s/'opus.stream.jsonl').open('w',encoding='utf-8') as out,(s/'opus.stderr.log').open('w',encoding='utf-8') as err:
 p=subprocess.Popen(a,cwd=s,stdin=subprocess.PIPE,stdout=out,stderr=err,env=env)
 (s/'OPUS_PROCESS.json').write_text(json.dumps({'argv':a,'pid':p.pid,'started':start,'completion_consumer':'parent subagent independent verification in this invocation'},indent=2))
 p.communicate((s/'OPUS_BRIEF.md').read_bytes(),timeout=1100)
(s/'OPUS_EXIT.json').write_text(json.dumps({'exit':p.returncode,'started':start,'finished':time.time()},indent=2))
print('opus exit',p.returncode)
