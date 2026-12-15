import subprocess,pathlib,time,json,os
s=pathlib.Path(__file__).resolve().parent
exe=r'C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
a=[exe,'-p','--resume','8b32c850-2a49-429b-a350-00bccde06442','--model','claude-opus-5-5','--max-turns','1','--max-budget-usd','2.0','--effort','medium','--output-format','stream-json','--verbose','--tools','Read,Edit,Write,Bash','--allowedTools','Read,Edit,Write,Bash','--permission-mode','acceptEdits','--setting-sources','']
env=dict(os.environ);env['PYTHONDONTWRITEBYTECODE']='1'
with (s/'opus.final.stream.jsonl').open('w',encoding='utf-8') as out,(s/'opus.final.stderr.log').open('w',encoding='utf-8') as err:
 p=subprocess.Popen(a,cwd=s,stdin=subprocess.PIPE,stdout=out,stderr=err,env=env)
 (s/'OPUS_FINAL_PROCESS.json').write_text(json.dumps({'argv':a,'pid':p.pid,'started':time.time()},indent=2))
 p.communicate((s/'OPUS_FINAL_ONE_TURN.md').read_bytes(),timeout=500)
(s/'OPUS_FINAL_EXIT.json').write_text(json.dumps({'exit':p.returncode,'finished':time.time()},indent=2))
print('opus final exit',p.returncode)
