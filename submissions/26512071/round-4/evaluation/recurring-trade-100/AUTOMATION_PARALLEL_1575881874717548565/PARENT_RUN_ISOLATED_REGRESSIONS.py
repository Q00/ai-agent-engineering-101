"""Parent transport harness; no author policy changes, no live calls."""
from pathlib import Path
import sys,os,json,hashlib,unittest,time
S=Path(__file__).resolve().parent
R=S.parents[2]
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sys.dont_write_bytecode=True
sys.path[:0]=[str(S/'candidate'),str(S),str(R),str(R.parents[2]/'scripts/round4'),str(S.parent)]
import test_recurring_trade_guard as base
base.FIXTURES=S/'fx' # Windows MAX_PATH: prior 260-character fixture filenames cannot be opened
# Wiring module asserts all four actual __file__ paths and re-imports copies.
import test_wiring_candidate as wiring
import scope_launch_candidate as L
oldrel=L.REL
L.REL=str(S.relative_to(R)).replace('\\','/')
L.ALLOWLIST=tuple(p.replace(oldrel,L.REL) for p in L.ALLOWLIST)
# Preserve the immutable original SourceTransport bytes; bind fixture sources by global transport parameters only.
import scope_forge_gate as fg
prior=S.parent/'SCOPE_EXPANSION_1575830041672032368'
fg.LIVE=fg.GateConfig(prior/'gate_state/live',prior/'PARENT_RUN_ACCEPTANCE.json',prior/'PARENT_CORRECTION_ADMISSION.json','live')
import selftest_fix.test_sdk_forge_selftest as sdk
import test_source_reader_dispatch as reader
import test_scope_forge_gate as gate
import test_scope_amendment as amendment
import test_scope_routing as routing
import test_owned_integration as owned
mods=[base,amendment,routing,gate,owned,wiring,reader,sdk]
mods_by_name={m.__name__:m for m in mods}
if len(sys.argv)>1: mods=[mods_by_name[n] for n in sys.argv[1:]]
files={n:sys.modules[n].__file__ for n in wiring.NAMES}
assert all(Path(p).resolve().parent==S/'candidate' for p in files.values()),files
out=[]
for m in mods:
 suite=unittest.defaultTestLoader.loadTestsFromModule(m)
 start=time.time()
 with (S/('PARENT_REGRESSION_'+m.__name__.replace('.','_')+'.txt')).open('w',encoding='utf-8') as f:
  result=unittest.TextTestRunner(stream=f,verbosity=2).run(suite)
 out.append({'module':m.__name__,'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),'success':result.wasSuccessful(),'elapsed':time.time()-start})
 print(json.dumps(out[-1]),flush=True)
(S/'PARENT_REGRESSIONS.json').write_text(json.dumps({'candidate_files':files,'source_transport_sha256':hashlib.sha256(Path(L.__file__).read_bytes()).hexdigest(),'source_allowlist':L.ALLOWLIST,'results':out,'total':sum(r['tests_run'] for r in out),'success':all(r['success'] for r in out),'business_artifact_positive':False},indent=2),encoding='utf-8')
sys.exit(0 if all(r['success'] for r in out) else 1)
