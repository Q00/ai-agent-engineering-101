"""Parent isolated regression for the actual installed Desk/Gated/SourceTransport MRO."""
import sys,json,tempfile,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SCOPE=HERE.parent/'SCOPE_EXPANSION_1575830041672032368'
KIT=ROOT.parents[2]/'scripts/round4'
sys.path[:0]=[str(HERE),str(ROOT),str(SCOPE),str(KIT)]
import agent_kit as kit
import hold_maintenance as hm
import market_runtime
import scope_forge_gate as gate
import scope_launch_candidate as launch

class MaintenanceMRO(unittest.TestCase):
 def test_complete_initialized_chain_and_original_sdk_resolver(self):
  with tempfile.TemporaryDirectory() as td:
   base=Path(td);root=base/'fixture';root.mkdir()
   approval=hm.make_approval(root);approval['parent_accepted']=True
   ap=base/'approval.json';ap.write_text(json.dumps(approval),encoding='utf-8')
   original_signer=kit.Signer
   result=hm.install(kit,root,ap);self.assertTrue(result['installed'],result)
   signer=original_signer({},root)
   try:
    with market_runtime.installed(kit,None):
     C=launch.source_transport(gate.gated_toolbox(kit.Toolbox,gate.Gate(gate.test_config(root/'gate'))),{})
     kit.Toolbox=C
     box=C(root,{'signer':signer,'tokens':{},'addresses':{},'market':'https://fixture.invalid','name':'fixture'})
     self.assertTrue(hm.install_ready(root))
     self.assertFalse(hm.install_ready(base/'other'))
     self.assertIs(hm.resolve_sdk_signer(signer),original_signer)
     self.assertIsNone(box.handler('a2a'))
     for name,args in [('call',('any',{})),('run',('any','execute',{})),('forge',())]:
      with self.assertRaises(hm.MaintenanceClosed):getattr(box,name)(*args)
     for op in ['sign','sign_jwt']:
      with self.assertRaises(PermissionError):signer.do({'op':op,'role':'shop','payload':{}})
     self.assertEqual(signer.caps,{})
     saved=box.run;box.run=lambda *a,**k:None
     self.assertFalse(hm.install_ready(root))
     box.run=saved;self.assertTrue(hm.install_ready(root))
   finally:
    signer.http.shutdown();signer.http.server_close()
    if hm._INSTALL:
     hm._rollback(hm._INSTALL);hm._INSTALL=None

if __name__=='__main__':unittest.main(verbosity=2)
