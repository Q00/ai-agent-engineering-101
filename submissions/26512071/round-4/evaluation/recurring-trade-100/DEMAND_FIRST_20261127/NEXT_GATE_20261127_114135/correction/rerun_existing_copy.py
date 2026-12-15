"""STAGE 수신 파일을 덮어쓰지 않고 원 35(baseline/candidate)와 guard27을 재실행하여 TASK에 영수증 저장."""
from pathlib import Path
import os,sys,subprocess,json,hashlib
T=Path(__file__).resolve().parent; S=T.parent.parent;  # correction copy: receipts in correction/, originals untouched
R=S.parents[2]; E=S.parent
mods35=['test_parent_native_financial_safety','test_parent_sold_journal_quote','test_c2_vertical','test_b1_restock_price','test_parent_new_lot_price_gate','test_parent_operational_scripts','test_c3_refresh_caller','test_opus_facts_01']
env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')}
env.update(PYTHONNOUSERSITE='1',PYTHONUTF8='1');(T/'tmp').mkdir(exist_ok=True);env['TEMP']=env['TMP']=str(T/'tmp')
out={}
for mode,mods in (('baseline',mods35),('candidate',mods35),('guard27',['test_recurring_trade_guard'])):
  pre=[str(S/'candidate')] if mode=='candidate' else []
  code=f"import sys,unittest; sys.path[:0]={pre+[str(R),str(E),str(R.parents[2]/'scripts/round4')]!r}; import recurring_trade_runtime as rt; print('RUNTIME_PATH='+rt.__file__,flush=True); r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames({mods!r})); sys.exit(not r.wasSuccessful())"
  args=[str(R/'.venv/Scripts/python.exe'),'-c',code]
  p=subprocess.run(args,cwd=R,env=env,capture_output=True,text=True,encoding='utf-8',timeout=300)
  (T/f'rerun_{mode}.txt').write_text(p.stdout+'\n'+p.stderr,encoding='utf-8')
  tail=[l for l in p.stderr.splitlines() if l.startswith(('Ran ','OK','FAILED'))]
  fails=[l for l in p.stderr.splitlines() if l.startswith(('FAIL:','ERROR:'))]
  out[mode]={'argv':args,'cwd':str(R),'exit':p.returncode,'summary':tail,'failures':fails,'runtime_path':[l for l in p.stdout.splitlines() if l.startswith('RUNTIME_PATH=')]}
(T/'RERUN_EXISTING.json').write_text(json.dumps(out,indent=1,ensure_ascii=False),encoding='utf-8')
print(json.dumps({k:(v['exit'],v['summary'],v['failures']) for k,v in out.items()},ensure_ascii=False))
