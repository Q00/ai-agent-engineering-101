from pathlib import Path
import json,subprocess,os,time
T=Path(__file__).resolve().parent;R=T.parents[2];P=T.parent/'CONTINUE_1575716834458468373';E=T.parent;K=R.parents[2]/'scripts/round4';PY=R/'.venv/Scripts/python.exe'
env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')};env.update(PYTHONUTF8='1',PYTHONNOUSERSITE='1')
rep=[]
suites={'owned17':([str(PY),'-I',str(P/'tests/test_quote_guard.py')],P),'guard27':([str(PY),'-c',f"import sys,unittest;sys.path[:0]={[str(R),str(E),str(K)]!r};s=unittest.defaultTestLoader.loadTestsFromNames(['test_recurring_trade_guard']);r=unittest.TextTestRunner(verbosity=2).run(s);sys.exit(not r.wasSuccessful())"],R)}
for name,(argv,cwd) in suites.items():
 c=subprocess.run(argv,cwd=cwd,env=env,stdin=subprocess.DEVNULL,capture_output=True,encoding='utf-8',timeout=180)
 (T/f'PARENT_INDEPENDENT_{name}.stdout.txt').write_text(c.stdout,encoding='utf-8');(T/f'PARENT_INDEPENDENT_{name}.stderr.txt').write_text(c.stderr,encoding='utf-8')
 rep.append({'name':name,'argv':argv,'cwd':str(cwd),'rc':c.returncode,'summary':c.stderr.splitlines()[-4:]})
(T/'PARENT_INDEPENDENT_BASELINE.json').write_text(json.dumps(rep,indent=2),encoding='utf-8');print(json.dumps(rep,indent=2))
