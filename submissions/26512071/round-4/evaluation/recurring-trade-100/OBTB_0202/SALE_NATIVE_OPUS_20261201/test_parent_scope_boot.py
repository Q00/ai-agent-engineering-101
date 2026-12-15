"""Real source-pinned Scope install_hook + installed runtime/UTF8 wrappers + original SDK cmd_run.
Disposable Root, test-config gate/marker; no generation.json, live counter, actor or real join/model/keys.
Run separately from older tests so candidate modules are selected BEFORE root-runtime imports.
"""
from pathlib import Path
from contextlib import contextmanager
import json,sys
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
STAGE=HERE.parent.parent/'SCOPE_EXPANSION_1575830041672032368'
sys.path.insert(0,str(STAGE))
import scope_launch_candidate as scope
PINS=scope.closure()['sources'];scope.preload_candidate(PINS)
import market_runtime,forge_utf8_runtime
import test_parent_sdk_boot as B

class ScopeBoot(B.SDKBoot):
 test_final_signer_factory_return_is_adapted=None
 def before_sale(self,t,composition,act,url):
  import urllib.request
  sig=t.box.ctx['signer']
  with self.assertRaises(PermissionError):sig.grant(scope.gate_mod.ALLOWED,scope.gate_mod.EXPECTED_PERMISSION,30)
  self.assertEqual(sig.caps,{})
  args={'task_id':'fixture-trusted-test','data':{'sku':B.S.SKU}}
  gate=B.S.sn.gate(t.root,{'units':t.market.units},{B.S.SKU:B.S.UNIT},args,B.T.SHOP,t.clock)
  permit=B.S.sn.Permit(gate,B.T.SHOP,url)
  sig.open_scope(permit)
  try:
   with sig.test_capabilities(True):cap=sig.grant(B.S.sn.TOOL,{'wallet':['sign_jwt'],'identity':['shop']},30)
  finally:sig.close_scope()
  self.assertIs(sig.caps[cap]['trusted_test'],True)
  payload={'id':B.T.SHOP,'shop':B.T.SHOP,'shop_url':url,'item':B.S.SKU,'price':act['price'],
           'task':args['task_id'],'currency':'credits','unit':B.S.UNIT,'claim':'C','warranty_hours':0,
           'private':True,'iat':t.clock,'cert':t.market.units[0]['cert']}
  def forbidden():
   req=urllib.request.Request(sig.url,data=json.dumps({'cap':cap,'op':'sign_jwt','role':'shop','payload':payload}).encode())
   with urllib.request.urlopen(req,timeout=3)as response:value=json.load(response)
   self.assertEqual(set(value),{'error'},'Trusted test capability must not mint even a permit-matching JWT')
  try:t.run_tool(forbidden,t.clock);self.assertEqual(t.signs,[])
  finally:sig.revoke(cap)
 @contextmanager
 def composition(self,t,args):
  holder={};old=B.kit.cmd_run;marker=t.root/'.kit/fixture-scope-boot-marker.json'
  gate=scope.gate_mod.Gate(scope.gate_mod.test_config(t.root/'.kit/fixture-forge-gate'))
  acc={'sources':PINS,'request_nonce':'offline-scope-boot','request_sha256':'0'*64}
  def builder(kit,args):
   holder['composition']=B.boot.Composition(kit,B.miniapp,B.chm,t.root,t.sd,'fixture',B.T.I.KEY,
                 clock=lambda:t.clock,shop=B.T.SHOP)
   return holder['composition']
  class Proxy:
   @property
   def runtime(self):return holder['composition'].runtime
  try:
   with B.boot.after_scope(scope,builder):scope.install_hook(B.kit,gate,marker,acc)
   # Scope hook captures the verified callback; restoring installer does not remove cmd_run's chain.
   with market_runtime.installed(B.kit,None),forge_utf8_runtime.installed(B.kit):
    with patch.object(B.kit.Mind,'loop',lambda m:None),patch.object(B.kit.Model,'complete',side_effect=AssertionError('Model forbidden')):
     yield Proxy()
   proof=json.loads(marker.read_text(encoding='utf-8'))
   self.assertTrue(all(proof['checks'].values()),proof['checks'])
   self.assertEqual(gate.status()['slots'],{'original':'OPEN','correction':'OPEN'})
  finally:B.kit.cmd_run=old

if __name__=='__main__':B.unittest.main()
