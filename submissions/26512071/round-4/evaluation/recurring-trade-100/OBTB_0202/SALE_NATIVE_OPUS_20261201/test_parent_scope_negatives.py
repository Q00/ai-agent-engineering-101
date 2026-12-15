"""Final real Scope/SDK startup surface negatives, not the manual-app harness."""
import json,urllib.request,unittest
from unittest.mock import patch
import test_parent_scope_boot as Q
B=Q.B

class AuthorityGone(Q.ScopeBoot):
 scenario='authority'
 def before_sale(self,t,composition,act,url):
  if self.scenario=='authority':(t.sd/'SALE_SERVICE_ACTIVATION.json').unlink()
  elif self.scenario=='held':t.seed_held()
  cm=patch.object(B.ss,'source_closure_sha',return_value='0'*64)if self.scenario=='source'else B.contextlib.nullcontext()
  with cm:
   self.assertEqual(t.sale({'sku':B.S.SKU})[0],503)
   card=json.load(urllib.request.urlopen(url+'/.well-known/agent-card.json',timeout=3))
   self.assertEqual(card.get('products'),[])
  self.assertEqual(t.signs,[])
  self.assertFalse((t.sd/'SIGN_JOURNAL.jsonl').exists())
  self.assertFalse((t.sd/('CLAIM_%s.json'%B.S.UNIT)).exists())
  self.assertTrue(B.chm.install_ready(t.root))
  return False
class SourceDrift(AuthorityGone):scenario='source'
class HeldAfterBoot(AuthorityGone):scenario='held'

if __name__=='__main__':unittest.main()
