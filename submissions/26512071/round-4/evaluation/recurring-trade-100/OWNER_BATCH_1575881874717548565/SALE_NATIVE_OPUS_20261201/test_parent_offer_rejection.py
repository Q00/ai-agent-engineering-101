"""Reject the previous self-reported candidate even when a caller supplies a fake consumer."""
import json,tempfile,unittest
from pathlib import Path
import test_native_offer_approval as old
import native_offer_approval as n
class ParentForgery(unittest.TestCase):
 def test_foreign_certificate_and_expiry_never_admit(self):
  with tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')as td:
   stage=old.fixture_stage(td)
   inv=json.loads((stage/'authenticated_inventory_private.json').read_text())
   inv['raw'].update(root='foreign',wallet='foreign',shop_url='https://foreign.invalid')
   inv['raw']['units'][0].update(expires_at=1,cert={'cert':{'grade':'A','shop':'foreign'},'sig':'invalid'})
   (stage/'authenticated_inventory_private.json').write_text(json.dumps(inv))
   cfg=n.Config(Path(td)/'pointer.json',Path(td)/'out',Path(td)/'key')
   ptr={'schema':n.POINTER_SCHEMA,'stage_dir':str(stage),'result_sha256':n.sha256((stage/'RESULT.json').read_bytes()),
        'own_aliases_derived':True,'own_alias_source':'signed_journal_payload_shop_url'}
   cfg.pointer_path.write_text(json.dumps(ptr))
   with self.assertRaises(n.Refuse):n.load_candidate(cfg,old.NOW,lambda *args:old.P)
if __name__=='__main__':unittest.main()
