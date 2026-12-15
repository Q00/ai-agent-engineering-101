from pathlib import Path
import subprocess,os,json,hashlib,time,sys
T=Path(__file__).resolve().parent;R=T.parents[2];E=T.parent;S=R.parents[2]/'scripts/round4';PY=R/'.venv/Scripts/python.exe'
mods=['test_parent_native_financial_safety','test_parent_sold_journal_quote','test_c2_vertical','test_b1_restock_price','test_parent_new_lot_price_gate','test_parent_operational_scripts','test_c3_refresh_caller','test_opus_facts_01']
env={k:v for k,v in os.environ.items() if k.upper() not in ('PYTHONPATH','PYTHONHOME','PYTHONUSERBASE','__PYVENV_LAUNCHER__')};env.update(PYTHONUTF8='1',PYTHONNOUSERSITE='1');(T/'parent_tmp').mkdir(exist_ok=True);env.update(TEMP=str(T/'parent_tmp'),TMP=str(T/'parent_tmp'))
protected=['recurring_trade_guard.py','tools/safe_restock_100/logic.py','tools/.deprecated/safe_restock_100@5/logic.py','recurring_trade_runtime.py','market_runtime.py']
def snap():return {p:hashlib.sha256((R/p).read_bytes()).hexdigest() for p in protected if (R/p).is_file()}
before=snap();out={}
for mode,modules in [('baseline35',mods),('guard27',['test_recurring_trade_guard'])]:
 code=f"import sys,unittest;sys.path[:0]={[str(R),str(E),str(S)]!r};s=unittest.defaultTestLoader.loadTestsFromNames({modules!r});ids=[];f=lambda x:[f(y) for y in x] if isinstance(x,unittest.TestSuite) else ids.append(x.id());f(s);print('UNIQUE_IDS='+str(len(set(ids))),flush=True);r=unittest.TextTestRunner(verbosity=2).run(s);sys.exit(not r.wasSuccessful())"
 a=[str(PY),'-c',code];p=subprocess.run(a,cwd=R,env=env,capture_output=True,text=True,encoding='utf-8',timeout=600)
 (T/f'PARENT_{mode}.stdout.txt').write_text(p.stdout,encoding='utf-8');(T/f'PARENT_{mode}.stderr.txt').write_text(p.stderr,encoding='utf-8')
 out[mode]={'argv':a,'cwd':str(R),'returncode':p.returncode,'stdout':f'PARENT_{mode}.stdout.txt','stderr':f'PARENT_{mode}.stderr.txt','summary':[l for l in p.stderr.splitlines() if l.startswith(('Ran ','OK','FAILED','FAIL:','ERROR:'))]}
receipt={'at':time.time(),'suites':out,'protected_before':before,'protected_after':snap()};(T/'PARENT_BASELINE.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt,indent=2))
