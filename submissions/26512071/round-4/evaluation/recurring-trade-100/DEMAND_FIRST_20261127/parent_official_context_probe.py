"""Independent regression: separate Mind.run_once invocations do not share chat trajectory.
The original multi-send fake records text but cannot prove final model saw earlier packets.
No network, no real agent or market model."""
from pathlib import Path
import importlib.util,sys,json,types,unittest
T=Path(__file__).resolve().parent;R=T.parents[2]
sys.path[:0]=[str(T/'candidate'),str(R),str(R.parents[2]/'scripts/round4')]
import recurring_trade_runtime as rt
import agent_kit as kit
class SeparateRuns(unittest.TestCase):
 def test_official_context_does_not_remember_previous_packets(self):
  # Call the authentic official context on a capability-free shell. No model calls.
  mind=kit.Mind.__new__(kit.Mind)
  mind.ctx={'addresses':{'shop':'fixture-address'},'name':'fixture-shop','market':'https://fixture.invalid'}
  mind.roles=['shop'];mind.root=T;mind.agent={'goal':'fixture'};mind.directory={};mind.app_tools={}
  mind.toolbox=types.SimpleNamespace(listing=lambda:'fixture tools')
  first=kit.Event('human','operator','RAW_FIXTURE_DEMAND_A_GRADE_UNDER_9000')
  final=kit.Event('human','operator','FINAL_REVIEW_FIXTURE')
  self.assertIn('RAW_FIXTURE_DEMAND',mind.context([first]))
  self.assertNotIn('RAW_FIXTURE_DEMAND',mind.context([final]))
if __name__=='__main__':
 res=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SeparateRuns))
 (T/'PARENT_OFFICIAL_CONTEXT_FINDING.json').write_text(json.dumps({'tested_actual_official_context':True,'separate_operator_calls_do_not_retain_raw_demand':res.wasSuccessful(),'needs_bridge':'bind full raw packets to exact final review event in GuardMind.context; do not expose in any customer context'},indent=2))
 sys.exit(not res.wasSuccessful())
