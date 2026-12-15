"""Hermes independent release-packet verification; no production writes."""
from pathlib import Path
import subprocess,os,json,hashlib,sys,importlib.util,time
T=Path(__file__).resolve().parent;R=T.parents[2];M=T/'migration';PY=str(R/'.venv/Scripts/python.exe')
E=dict(os.environ)
for k in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__'): E.pop(k,None)
E.update(PYTHONNOUSERSITE='1',PYTHONUTF8='1',TEMP='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch',TMP='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')
H=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).is_file() else None
s=importlib.util.spec_from_file_location('ar',T/'apply_release.py');ar=importlib.util.module_from_spec(s);s.loader.exec_module(ar)
before=ar.frozen_check();out={'frozen_before':before,'runs':{}}
for name,file,extra in [('phase_root','test_migration_phase.py',{}),('phase_candidate','test_migration_phase.py',{'MIGRATION_RUNTIME':'candidate'}),('fullapply','test_migration_full_apply.py',{}),('postforge7','test_apply_release_postforge.py',{}),('reload','test_parent_reload.py',{})]:
 a=[PY,'-s',str(M/file)];p=subprocess.run(a,cwd=R,env=dict(E,**extra),capture_output=True,text=True,encoding='utf-8',timeout=300)
 for suffix,text in [('stdout',p.stdout),('stderr',p.stderr)]: (T/('PARENT_MIGRATION_FINAL_'+name+'.'+suffix+'.txt')).write_text(text,encoding='utf-8')
 tests=[l.split(' (',1)[0] for l in p.stderr.splitlines() if l.startswith('test_')]
 out['runs'][name]={'argv':a,'cwd':str(R),'environment':{k:dict(E,**extra)[k] for k in ('PYTHONNOUSERSITE','PYTHONUTF8','TEMP','TMP')},'MIGRATION_RUNTIME':extra.get('MIGRATION_RUNTIME'),'returncode':p.returncode,'summary':[l for l in p.stderr.splitlines() if l.startswith(('Ran ','OK','FAILED'))],'test_ids':tests,'stdout_path':'PARENT_MIGRATION_FINAL_'+name+'.stdout.txt','stderr_path':'PARENT_MIGRATION_FINAL_'+name+'.stderr.txt'}
 print(name,p.returncode,out['runs'][name]['summary'],flush=True)
out['frozen_after']=ar.frozen_check();out['production_run_pin_absent']=not (T/'PARENT_RUN_ACCEPTANCE.json').exists();out['candidate_hashes']={f:H(T/'candidate'/f) for f in ar.FILES};out['migration_source_hashes']={p.name:H(p) for p in M.glob('*.py')};out['at']=time.time();out['passed']=all(x['returncode']==0 for x in out['runs'].values()) and out['frozen_after']['frozen_ok'] and out['production_run_pin_absent']
(T/'PARENT_MIGRATION_FINAL_VERIFICATION.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps({'passed':out['passed'],'frozen':out['frozen_after'],'run_pin_absent':out['production_run_pin_absent']},indent=2));sys.exit(not out['passed'])
