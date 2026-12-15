"""Independent executor: fixed offline tests, candidate preimport asserted, clean child env."""
from pathlib import Path
import os,sys,subprocess,json,time,hashlib
T=Path(__file__).resolve().parent; R=T.parents[2]; E=T.parent
modules=['test_parent_native_financial_safety','test_parent_sold_journal_quote','test_c2_vertical','test_b1_restock_price','test_parent_new_lot_price_gate','test_parent_operational_scripts','test_c3_refresh_caller','test_opus_facts_01']
env=dict(os.environ)
for k in list(env):
 if k.upper() in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__'):env.pop(k)
env['PYTHONNOUSERSITE']='1';env['PYTHONUTF8']='1';env['TEMP']=env['TMP']=str(T/'tmp');(T/'tmp').mkdir(exist_ok=True)
mode=sys.argv[1] if len(sys.argv)>1 else 'baseline'
code="import sys,pathlib,unittest; T=pathlib.Path("+repr(str(T))+"); R=T.parents[2]; E=T.parent; sys.path[:0]=[str(T/'candidate'),str(R),str(E),str(R.parents[2]/'scripts/round4')]; "
if mode=='baseline':code="import sys,pathlib,unittest; T=pathlib.Path("+repr(str(T))+"); R=T.parents[2]; E=T.parent; sys.path[:0]=[str(R),str(E),str(R.parents[2]/'scripts/round4')]; "
code+="import recurring_trade_runtime as rt; print('RUNTIME_PATH='+rt.__file__,flush=True); "
if mode!='baseline':code+="assert pathlib.Path(rt.__file__).resolve()==(T/'candidate/recurring_trade_runtime.py').resolve(); "
code+="suite=unittest.defaultTestLoader.loadTestsFromNames("+repr(modules)+"); result=unittest.TextTestRunner(verbosity=2).run(suite); sys.exit(not result.wasSuccessful())"
args=[str(R/'.venv/Scripts/python.exe'),'-c',code]
p=subprocess.run(args,cwd=R,env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
out=T/(mode+'_35tests.txt');out.write_text(p.stdout+'\n'+p.stderr,encoding='utf-8')
(T/(mode+'_35tests.json')).write_text(json.dumps({'argv':args,'cwd':str(R),'exit':p.returncode,'runtime_sha256':hashlib.sha256(((R if mode=='baseline' else T/'candidate')/'recurring_trade_runtime.py').read_bytes()).hexdigest(),'receipt':out.name},indent=2))
print(json.dumps({'mode':mode,'exit':p.returncode,'tail':p.stderr[-1500:]}));sys.exit(p.returncode)
