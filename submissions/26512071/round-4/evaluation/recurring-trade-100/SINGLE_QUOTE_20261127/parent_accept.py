"""Independent parent verification; never deploys or pays against a real service."""
from pathlib import Path
import hashlib,json,subprocess,os,time,sys
T=Path(__file__).resolve().parent;R=T.parents[2]
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
man=json.loads((T/'SOURCE_HASH_MANIFEST.json').read_text()); mismatches=[p for p,h in man['files'].items() if not (T/p).is_file() or sha(T/p)!=h]
before=json.loads((T/'PARENT_PROTECTED_BEFORE.json').read_text())['hashes']; protected=[p for p,h in before.items() if sha(R/p)!=h]
pre=json.loads((T/'raw/PRE_FORGE_STATE.json').read_text())['files']; final=json.loads((T/'raw/FINAL_STATE.json').read_text())['files']; state_drift={p:[h,final.get(p)] for p,h in pre.items() if final.get(p)!=h and 'demand_conditional_restock_100' not in p}
compiled=[]
for p in (T/'candidate').glob('*.py'):compile(p.read_bytes(),str(p),'exec');compiled.append(str(p.relative_to(T)))
e={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')};e.update(PYTHONNOUSERSITE='1',PYTHONUTF8='1')
old=json.loads((T/'RERUN_EXISTING.json').read_text()); cases={}
for name,rec in old.items():
 p=subprocess.run(rec['argv'],cwd=rec['cwd'],env=e,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',timeout=300)
 (T/f'PARENT_{name}.stdout.txt').write_text(p.stdout,encoding='utf-8');(T/f'PARENT_{name}.stderr.txt').write_text(p.stderr,encoding='utf-8')
 cases[name]={'argv':rec['argv'],'cwd':rec['cwd'],'returncode':p.returncode,'summary':[l for l in (p.stdout+p.stderr).splitlines() if l.startswith(('Ran ','OK','FAILED','FAIL:','ERROR:','UNIQUE_IDS=','FORGED_V2_WORKER'))]}
a=[str(R/'.venv/Scripts/python.exe'),'-I',str(T/'apply_release.py'),'--check-only','--receipt',str(T/'PARENT_CHECK_ONLY.json')];p=subprocess.run(a,cwd=T,env=e,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',timeout=30)
o={'at':time.time(),'status':'REJECTED_NOT_COMPLETE','manifest_mismatches':mismatches,'protected_drift':protected,'state_drift':state_drift,'compiled':compiled,'suites':cases,'checkonly':{'argv':a,'cwd':str(T),'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr},'actual_samequote_positive':False,'real_finance':False,'source_handoff_only':True}
(T/'PARENT_INDEPENDENT_ACCEPTANCE.json').write_text(json.dumps(o,indent=2,ensure_ascii=False),encoding='utf-8');print(json.dumps({'status':o['status'],'manifest_mismatches':mismatches,'protected_drift':protected,'state_drift':state_drift,'suites':{n:{'returncode':r['returncode'],'summary':r['summary']} for n,r in cases.items()},'checkonly_exit':p.returncode},ensure_ascii=False))
