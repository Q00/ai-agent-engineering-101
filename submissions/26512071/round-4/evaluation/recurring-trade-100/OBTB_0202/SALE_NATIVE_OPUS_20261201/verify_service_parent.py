import pathlib,json,hashlib,subprocess,os,time
import psutil
H=pathlib.Path(__file__).resolve().parent; R=H.parents[3]
a=[json.loads(x) for x in (H/'SERVICE_AUTHOR_STREAM.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
init=json.loads((H/'SERVICE_INIT_VERIFIED.json').read_text()); print('AUTHOR_PID_EXISTS',psutil.pid_exists(init['pid']))
proc=[]
for p in psutil.process_iter():
    try:
        if any('run_service_author.py' in x for x in p.cmdline()):proc.append({'pid':p.pid,'name':p.name()})
    except (psutil.Error,OSError):pass
print('LAUNCHER_PROCESSES',proc)
print('AUTHOR_WRITE_TOOLS',[(i,b.get('name'),b.get('input',{}).get('file_path')) for i,e in enumerate(a) for b in e.get('message',{}).get('content',[]) if isinstance(b,dict) and b.get('type')=='tool_use' and b.get('name') in ('Write','Edit')])
print('LAST_TOOL_RESULTS')
for e in a[-4:]:
    if e.get('type')=='user':
        for b in e.get('message',{}).get('content',[]):
            if isinstance(b,dict) and b.get('type')=='tool_result':print(str(b.get('content',''))[:1800])
before=json.loads((H/'SERVICE_PROTECTED_BEFORE.json').read_text()); drift=[{'path':k,'before':v,'after':hashlib.sha256(pathlib.Path(k).read_bytes()).hexdigest() if pathlib.Path(k).exists() else None} for k,v in before.items() if not pathlib.Path(k).is_file() or hashlib.sha256(pathlib.Path(k).read_bytes()).hexdigest()!=v]
print('PROTECTED_DRIFT',json.dumps(drift))
env=dict(os.environ,PYTHONIOENCODING='utf-8'); env['PATH']=str(R/'.venv/Scripts')+os.pathsep+env.get('PATH','')
t=time.time(); cmd=[str(R/'.venv/Scripts/python.exe'),str(H/'test_sale_service.py')]
p=subprocess.run(cmd,cwd=R,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=210)
(H/'SERVICE_PARENT_TEST.stdout.txt').write_text(p.stdout,encoding='utf-8');(H/'SERVICE_PARENT_TEST.stderr.txt').write_text(p.stderr,encoding='utf-8')
receipt={'argv':cmd,'cwd':str(R),'exit_code':p.returncode,'elapsed_seconds':time.time()-t,'protected_drift':drift,'author_init':init,'author_process_exists':psutil.pid_exists(init['pid']),'author_final_result_present':any(e.get('type')=='result' for e in a),'author_launcher_timeout_seconds':420,'cost_final_usd':None,'deployment':False}
(H/'SERVICE_PARENT_VERIFICATION.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print('PARENT_TEST',p.returncode,p.stdout[-7000:],p.stderr[-3000:])
