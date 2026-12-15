from pathlib import Path
import subprocess,os,json,time,hashlib,psutil
T=Path(__file__).resolve().parent;R=T.parents[2];PY=R/'.venv/Scripts/python.exe'
env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')};env.update(PYTHONUTF8='1',PYTHONNOUSERSITE='1')
cases={'official_native11':['-s',str(T/'tests/test_official_wrapper.py'),'--receipt',str(T/'logs/OFFICIAL_FORGE_RECEIPT.json')],'parent_native_supplement2':['-s',str(T/'tests/parent_native_supplement.py')],'release_checkonly':['-I',str(T/'apply_release.py'),'--check-only'],'gate_readonly':['-I',str(T/'verify_gate_state.py')]}
receipts=[]
for name,tail in cases.items():
 argv=[str(PY)]+tail
 p=subprocess.run(argv,cwd=R,env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',timeout=180)
 for suffix,txt in [('stdout',p.stdout),('stderr',p.stderr)]:
  with (T/f'PARENT_FINAL_{name}.{suffix}.txt').open('x',encoding='utf-8') as f:f.write(txt)
 row={'name':name,'argv':argv,'cwd':str(R),'rc':p.returncode,'summary':p.stderr.splitlines()[-6:]};receipts.append(row);print(json.dumps(row,ensure_ascii=False))
rep={'at':time.time(),'execution':receipts}
with (T/'PARENT_FINAL_EXECUTION.json').open('x',encoding='utf-8') as f:json.dump(rep,f,indent=2)
