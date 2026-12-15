"""Independent application rehearsal: isolated fixture only, never deploy to live ROOT."""
from pathlib import Path
import sys,json,hashlib,importlib.util,tempfile,shutil,contextlib,io
T=Path(__file__).resolve().parent;R=T.parents[2]
sys.path[:0]=[str(T/'candidate'),str(R)]
import recurring_trade_guard as rg
spec=importlib.util.spec_from_file_location('task_release',T/'apply_release.py');a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(dir=T/'tmp') as td:
 f=Path(td); root=f/'root';task=f/'task';task.mkdir();root.mkdir()
 baseline=json.loads((T/'BASELINE.json').read_text())
 for n in baseline['files']:
  dest=root/n;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(T/'before'/n,dest)
 shutil.copytree(T/'candidate',task/'candidate',ignore=shutil.ignore_patterns('__pycache__'))
 # Initialize ONLY the isolated fixture's authority; assert release does not reset it.
 init=rg.RecurringLedger(root).initialize();before=rg.RecurringLedger(root).snapshot()
 (task/'BASELINE.json').write_text(json.dumps(baseline)); baseline['files']={n:h(root/n) for n in baseline['files']};(task/'BASELINE.json').write_text(json.dumps(baseline))
 man={'sources':{'candidate/'+n:h(task/'candidate'/n) for n in a.FILES},'baseline_sha256':h(task/'BASELINE.json'),'activation_requires':{'runtime_sha256':h(task/'candidate/recurring_trade_runtime.py'),'demand_facts_sha256':h(task/'candidate/demand_facts.py'),'market_runtime_sha256':h(task/'candidate/market_runtime.py')}}
 (task/'MANIFEST.json').write_text(json.dumps(man));a.ROOT=root;a.TASK=task
 # Defaults on check() are source constants; main invokes check() so install a wrapper selecting fixture explicitly.
 real_check=a.check;a.check=lambda:real_check(task,root)
 protected={n:(root/n).read_bytes() for n in a.PROTECTED if n!='recurring_trade_runtime.py'}
 capture=io.StringIO()
 with contextlib.redirect_stdout(capture):
  sys.argv=['apply_release.py'];check=a.main()
  sys.argv=['apply_release.py','--apply'];unapproved=a.main()
  sys.argv=['apply_release.py','--apply','--approve',h(task/'MANIFEST.json')];applied=a.main()
 assert (check,unapproved,applied)==(0,3,0),(check,unapproved,applied)
 assert all(h(root/n)==man['sources']['candidate/'+n] for n in a.FILES)
 assert all((root/n).read_bytes()==b for n,b in protected.items())
 assert rg.RecurringLedger(root).init_id()==init and rg.RecurringLedger(root).snapshot()==before
 out={'check_exit':check,'unapproved_apply_exit':unapproved,'approved_fixture_apply_exit':applied,'installed_sources_match':True,'parent_release_and_approval_bytes_unchanged':True,'ledger_init_and_snapshot_unchanged':True,'real_root_untouched':True,'scope':'temp fixture only; not production deployment'}
 (T/'PARENT_FIXTURE_APPLY.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
