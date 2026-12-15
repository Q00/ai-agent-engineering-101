from pathlib import Path
import subprocess,json,os,sys,hashlib
T=Path(__file__).resolve().parent;R=T.parents[2]
env=dict(os.environ)
for k in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__'):env.pop(k,None)
env.update(PYTHONNOUSERSITE='1',PYTHONUTF8='1')
cmds={'frozen_check':[str(R/'.venv/Scripts/python.exe'),'-I',str(T/'apply_release.py'),'--check-only'],'release7':[str(R/'.venv/Scripts/python.exe'),'-s',str(T/'tests/test_apply_release.py')]}
if len(sys.argv)>1:
 cmds={'phase_tests':[str(R/'.venv/Scripts/python.exe'),'-s',str(T/'migration'/sys.argv[1])]}
out={}
for n,a in cmds.items():
 p=subprocess.run(a,cwd=R,capture_output=True,text=True,encoding='utf-8',env=env,timeout=240)
 (T/('MIGRATION_PARENT_'+n+'.stdout.txt')).write_text(p.stdout,encoding='utf-8')
 (T/('MIGRATION_PARENT_'+n+'.stderr.txt')).write_text(p.stderr,encoding='utf-8')
 out[n]={'argv':a,'cwd':str(R),'returncode':p.returncode,'stdout':p.stdout[-1800:],'stderr':p.stderr[-2500:]}
print(json.dumps(out,indent=2))
(T/('MIGRATION_PARENT_'+('PHASE' if len(sys.argv)>1 else 'PREFLIGHT')+'.json')).write_text(json.dumps(out,indent=2),encoding='utf-8')
sys.exit(any(v['returncode'] for v in out.values()))
