"""Parent-owned bounded exact-author launch and ownership receipt, no financial activity."""
import datetime, hashlib, json, os, pathlib, subprocess, sys, time
import psutil
R=pathlib.Path(__file__).resolve().parents[2]; E=pathlib.Path(__file__).parent
lease=E/'supervisor-action.lease'
fd=os.open(lease,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'stage':'OPUS_FACTS_01'}
os.write(fd,json.dumps(identity).encode());os.close(fd)
try:
    for p in psutil.process_iter(['pid','name','cmdline','create_time']):
        cmd=' '.join(p.info['cmdline'] or [])
        if p.info['name'].lower()=='claude.exe' and ('OPUS-FACTS-01' in cmd or 'overnight-opus' in cmd):
            raise RuntimeError('matching author still live: '+str(p.info['pid']))
    exe=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
    assert exe.is_file()
    stamp=datetime.datetime.now().astimezone().isoformat()
    assert stamp<'2026-11-27T08:00:00+09:00'
    before={n:hashlib.sha256((R/n).read_bytes()).hexdigest() for n in ['recurring_trade_runtime.py','evaluation/recurring-trade-100/RECURRING_CONSUMER.py']}
    (E/'PARENT_FACTS_01_BEFORE.json').write_text(json.dumps(before,indent=2))
    argv=[str(exe),'-p','Read evaluation/recurring-trade-100/OPUS-FACTS-01.md and implement that exact bounded task.','--model','claude-opus-5-5','--tools','Read,Write,Edit,Bash','--allowedTools','Read,Write,Edit,Bash','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--effort','medium','--max-turns','12','--max-budget-usd','3','--output-format','stream-json','--verbose']
    env=os.environ.copy();env.update(PYTHONIOENCODING='utf-8',PYTHONUTF8='1',CLAUDE_CODE_DISABLE_AUTO_MEMORY='1')
    with (E/'claude-opus-facts-01.stream.jsonl').open('x',encoding='utf-8') as out,(E/'claude-opus-facts-01.stderr.log').open('x',encoding='utf-8') as err:
        child=subprocess.Popen(argv,cwd=R,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
        owner={'pid':child.pid,'created':psutil.Process(child.pid).create_time(),'model':'claude-opus-5-5','started_at':stamp,'argv':argv,'stream':'claude-opus-facts-01.stream.jsonl','result':'RESULT-OPUS-FACTS-01.json','consumer':'parent foreground consumes exact exit; existing changed-detector next tick fallback'}
        (E/'OPUS_FACTS_01_OWNERSHIP.json').write_text(json.dumps(owner,indent=2))
        stage=json.loads((E/'ACTIVE_STAGE.json').read_text(encoding='utf-8'));stage.update(stage='OVERNIGHT_OPUS_FACTS_01',author=owner,next_action='Consume FACTS01 saved bytes/exit, independent full29+new tests; parent release only after acceptance. Existing operational job paused. No monetary retries.')
        (E/'ACTIVE_STAGE.json').write_text(json.dumps(stage,ensure_ascii=False,indent=2),encoding='utf-8')
        timed=False
        try: child.wait(timeout=480)
        except subprocess.TimeoutExpired:
            timed=True
            actual=psutil.Process(child.pid)
            assert abs(actual.create_time()-owner['created'])<.001
            subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True);child.wait(timeout=20)
    result={'returncode':child.returncode,'timed_out':timed,'finished_at':datetime.datetime.now().astimezone().isoformat()}
    (E/'OPUS_FACTS_01_EXIT.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
    for line in (E/'claude-opus-facts-01.stream.jsonl').read_text(encoding='utf-8').splitlines():
        try: row=json.loads(line)
        except ValueError: continue
        if row.get('type')=='result':print(json.dumps(row,ensure_ascii=False))
        if row.get('type')=='system' and row.get('subtype')=='init': print(json.dumps({k:row.get(k) for k in ['model','tools','session_id']}))
finally:
    if lease.exists() and json.loads(lease.read_text())==identity:lease.unlink()
