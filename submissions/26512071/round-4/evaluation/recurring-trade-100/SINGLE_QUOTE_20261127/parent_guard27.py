from pathlib import Path
import os,sys,subprocess,json,time
T=Path(__file__).resolve().parent;R=T.parents[2]
mods=['test_recurring_trade_guard']
env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')};env.update(PYTHONNOUSERSITE='1',PYTHONUTF8='1')
code="import sys,unittest; sys.path[:0]="+repr([str(R),str(T.parent),str(R.parents[2]/'scripts/round4')])+"; import recurring_trade_guard; print('GUARD_PATH='+recurring_trade_guard.__file__); s=unittest.defaultTestLoader.loadTestsFromNames("+repr(mods)+"); flatten=lambda x: [x] if isinstance(x,unittest.TestCase) else [t for c in x for t in flatten(c)]; ids=[x.id() for x in flatten(s)]; print('EXECUTIONS='+str(len(ids))+' UNIQUE='+str(len(set(ids)))); r=unittest.TextTestRunner(verbosity=2).run(s); sys.exit(not r.wasSuccessful())"
a=[str(R/'.venv/Scripts/python.exe'),'-c',code]
p=subprocess.run(a,cwd=R,env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',timeout=300)
(T/'PARENT_GUARD27.stdout.txt').write_text(p.stdout,encoding='utf-8');(T/'PARENT_GUARD27.stderr.txt').write_text(p.stderr,encoding='utf-8')
rec={'argv':a,'cwd':str(R),'returncode':p.returncode,'at':time.time(),'summary':[l for l in (p.stdout+p.stderr).splitlines() if l.startswith(('Ran ','OK','FAILED','EXECUTIONS=','GUARD_PATH='))]}
(T/'PARENT_GUARD27.json').write_text(json.dumps(rec,indent=2));print(json.dumps(rec));sys.exit(p.returncode)
