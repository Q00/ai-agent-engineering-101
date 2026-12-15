"""Independent read-consumption of LIVE cap with actual SDK spies, ephemeral signer, isolated tool copy.
No original forge or SDK grant may be reached. Only new live denial events are permitted (marked by this receipt)."""
from pathlib import Path
import sys,json,tempfile,shutil,hashlib,time
from unittest.mock import patch
T=Path(__file__).resolve().parent;R=T.parents[2];K=R.parents[2]/'scripts/round4'
sys.path[:0]=[str(T),str(R),str(K)]
import agent_kit as kit,market_runtime,forge_utf8_runtime,forge_gate,maroo
state=forge_gate.LIVE.state
before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in state.glob('*.json')}
assert (state/'admission.json').exists() and (state/'completion.json').exists()
denied_before=set((state/'denied').glob('*.json'))
base=Path(tempfile.mkdtemp(prefix='parent-livecap-',dir=T/'tmp'));root=base/'root';root.mkdir()
shutil.copytree(R/'tools/demand_quote_guard_100',root/'tools/demand_quote_guard_100')
(root/'logs').mkdir()
counts={'original_forge':0,'sdk_grant':0}
def no_forge(*a,**k):counts['original_forge']+=1;raise AssertionError('original forge unexpectedly reached')
def no_grant(*a,**k):counts['sdk_grant']+=1;raise AssertionError('SDK grant unexpectedly reached')
try:
 with patch.object(kit.Toolbox,'forge',no_forge),patch.object(kit.Signer,'grant',no_grant),patch.object(kit,'log',lambda *a:None),market_runtime.installed(kit,None),forge_utf8_runtime.installed(kit):
  signer=kit.Signer({'shop':maroo.Wallet.generate()},root)
  try:
   gate=forge_gate.Gate(forge_gate.LIVE);cls=forge_gate.gated_toolbox(kit.Toolbox,gate)
   tb=cls(root,{'signer':signer,'market':'https://market.ourolabs.ai','name':'parent-livecap-fixture','tokens':{},'addresses':{}})
   args={'name':forge_gate.ALLOWED,'logic':'PARENT PROBE MUST NEVER REACH ORIGINAL','test':'','permission':forge_gate.EXPECTED_PERMISSION}
   exhausted=tb.forge(args);assert 'already admitted' in exhausted
   nonallowed=tb.forge(dict(args,name='parent_probe_not_allowed'));assert 'only' in nonallowed
   blocked=tb.run(forge_gate.ALLOWED,'call',{});assert blocked['ok'] is False and 'parent' in blocked['error']
   assert counts=={'original_forge':0,'sdk_grant':0}
  finally:signer.http.shutdown();signer.http.server_close()
 after={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in state.glob('*.json')}
 assert after==before
 events=sorted(set((state/'denied').glob('*.json'))-denied_before)
 rep={'at':time.time(),'actual_live_scope_cap_consumed':True,'isolated_ephemeral_signer':True,'counts':counts,'admission_and_completion_unchanged':True,'new_parent_probe_denied_events':[str(p.relative_to(T)) for p in events],'results':{'exhausted':exhausted,'nonallowed':nonallowed,'pregrant':blocked}}
 (T/'PARENT_LIVE_CAP_PROBE.json').open('x',encoding='utf-8').write(json.dumps(rep,indent=2));print(json.dumps(rep,indent=2))
finally:shutil.rmtree(base,ignore_errors=True)
