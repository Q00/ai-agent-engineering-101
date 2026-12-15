"""Parent independent actual-Hermes environment probe; read-only, no model/payment."""
import importlib.util,json,os,pathlib,subprocess,sys
R=pathlib.Path(__file__).resolve().parents[2]; E=pathlib.Path(__file__).parent
s=importlib.util.spec_from_file_location('consumer',E/'RECURRING_CONSUMER.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
cmd=[str(R/'.venv/Scripts/python.exe'),str(R/'recurring_trade_runtime.py'),'status','--root',str(R)]
bad=subprocess.run(cmd,cwd=R,env=os.environ.copy(),capture_output=True,text=True,encoding='utf-8',timeout=30)
good=subprocess.run(cmd,cwd=R,env=c.child_env(),capture_output=True,text=True,encoding='utf-8',timeout=30)
status=json.loads(good.stdout) if good.returncode==0 else None
checks={'bad_exit':bad.returncode,'clean_exit':good.returncode,'actual_parent_version':sys.version,'parent':sys.executable,'status':status,'no_model_or_funds':True}
(E/'PARENT_FACTS_01_HERMES_PROBE.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
assert bad.returncode!=0,bad.stdout
assert good.returncode==0,good.stderr
assert not status['unresolved']
assert len(status['historical_sales'])==2
print(json.dumps(checks))
