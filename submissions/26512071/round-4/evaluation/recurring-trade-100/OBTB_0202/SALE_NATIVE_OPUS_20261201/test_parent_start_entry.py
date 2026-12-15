"""CLI preflight tests only; never starts/stops the real actor or writes its state."""
import unittest
from pathlib import Path
from unittest.mock import patch
import sale_bootstrap as boot
import sale_service as ss

class ParentEntry(unittest.TestCase):
 def test_production_state_override_rejected_before_boot(self):
  import types
  args=types.SimpleNamespace(state_dir=str(ss.STATE_DIR.parent/'not-shared'),maintenance_approval=None,
         route_approval=None,scope_approval=None)
  self.assertEqual(boot.start_parent(args,{},b'x'*32),(4,['production_shared_state_override']))
 def test_missing_real_root_phase_api_is_a_concrete_precondition(self):
  import types,hold_maintenance
  self.assertFalse(hasattr(hold_maintenance,'bootstrap_intact'))
  args=types.SimpleNamespace(state_dir=str(ss.STATE_DIR),maintenance_approval='missing',
                            route_approval='missing',scope_approval='missing')
  rc,issues=boot.start_parent(args,{},b'x'*32)
  self.assertEqual(rc,4);self.assertIn('root_hold_phase_api_not_deployed',issues)

 def test_mac_failure_rejected_before_any_boot_effect(self):
  import tempfile,types,time,json,sys
  import candidate_hold_maintenance as actual_candidate
  with tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')as folder:
   files=[]
   for name in ('hold.json','route.json','scope.json'):
    p=Path(folder)/name;p.write_text('{}',encoding='utf-8');files.append(str(p))
   args=types.SimpleNamespace(state_dir=str(ss.STATE_DIR),maintenance_approval=files[0],route_approval=files[1],scope_approval=files[2])
   now=time.time();a={'schema':ss.SCHEMA,'sku':ss.SKU,'unit':ss.UNIT,'grade':ss.GRADE,
     'activation_id':'negative-preflight-only','price':15000,'shop_url':'https://fixture.invalid',
     'created_at':now,'not_after':now+60,
     'price_source':{'kind':'parent_fresh_official','proposal_sha256':'f'*64,'ttl_expires_at':now+60,'reader_price':15000},
     'bind':ss.binding(ss.sn.ROOT,'0x'+'0'*40,'https://fixture.invalid','https://market.ourolabs.ai',1)}
   a=ss.sign_authority(a,b'x'*32)
   # Supply real candidate API functions, but do not install or fabricate a verified
   # result: MAC failure must precede every bootstrap/network/state-write effect.
   with patch.dict(sys.modules,{'hold_maintenance':actual_candidate}),patch.object(boot,'Composition',side_effect=AssertionError('must not boot')):
    rc,issues=boot.start_parent(args,a,b'y'*32)
   self.assertEqual(rc,4);self.assertIn('authority_mac',issues)

if __name__=='__main__':unittest.main()
