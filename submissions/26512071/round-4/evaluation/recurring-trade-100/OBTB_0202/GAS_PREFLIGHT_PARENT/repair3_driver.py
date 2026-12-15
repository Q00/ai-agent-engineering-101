import pathlib,hashlib,json,sqlite3,subprocess,os,time
O=pathlib.Path(__file__).resolve().parent
D=O.parent; R=D.parents[2]; C=O/'rejected_candidate'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def snap():
 db=R/'.kit/recurring_trade_100_v1.sqlite3'
 c=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
 tables={}
 for (t,) in c.execute("select name from sqlite_master where type='table' order by name").fetchall():
  rows=c.execute('select * from "'+t.replace('"','""')+'"').fetchall()
  tables[t]={'count':len(rows),'full_row_sha256':hashlib.sha256(repr(rows).encode()).hexdigest()}
 c.close()
 names=['owner_batch.py','native_transport.py','CONTINUOUS_BUY_APPROVAL.json','CONTINUOUS_BUY_CRON_JOB.json','PARENT_NEXT_WINDOW_CONTROL.json','CONTINUOUS_SUPERVISOR_STATE.json']
 protected={str(D/n):sha(D/n) for n in names if (D/n).is_file()}
 for n in ['gas_budget_guard.py','recurring_trade_guard.py']:
  if (R/n).exists(): protected[str(R/n)]=sha(R/n)
 return {'tables':tables,'db_sha256':sha(db),'protected':protected}
before=snap(); (O/'repair3_before.json').write_text(json.dumps(before,indent=2))
exe='C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
argv=[exe,'-p','Read ../repair3_brief.txt and execute immediately. First edit focused regression test, then RED/GREEN candidate fixes. No root production activation.','--model','claude-opus-5-5','--max-turns','10','--max-budget-usd','1.8','--output-format','stream-json','--verbose','--permission-mode','acceptEdits','--allowedTools','Read,Write,Edit,Bash,Glob,Grep','--disallowedTools','Agent,Task,WebSearch,WebFetch']
(O/'repair3_launch.json').write_text(json.dumps({'argv':argv,'cwd':str(C),'requested_model':'claude-opus-5-5'},indent=2))
with (O/'repair3_stream.jsonl').open('x',encoding='utf-8') as out,(O/'repair3_stderr.txt').open('x',encoding='utf-8') as err:
 p=subprocess.Popen(argv,cwd=C,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
 print(json.dumps({'pid':p.pid,'argv':argv}),flush=True)
 rc=p.wait()
events=[]; models=set()
for line in (O/'repair3_stream.jsonl').read_text(encoding='utf-8').splitlines():
 try:e=json.loads(line)
 except ValueError:continue
 if e.get('type')=='result':events.append(e)
 if e.get('type')=='assistant':models.add(e.get('message',{}).get('model',''))
after=snap(); (O/'repair3_after.json').write_text(json.dumps(after,indent=2))
result={'exit_code':rc,'actual_models':sorted(models),'results':events,'db_full_rows_unchanged':before['tables']==after['tables'],'db_file_unchanged':before['db_sha256']==after['db_sha256'],'protected_unchanged':before['protected']==after['protected'],'source_hashes':{n:sha(C/n) for n in ['owner_batch.py','native_transport.py','gas_receipts.py']}}
(O/'repair3_exit.json').write_text(json.dumps(result,indent=2),encoding='utf-8'); print(json.dumps(result,ensure_ascii=False),flush=True)
