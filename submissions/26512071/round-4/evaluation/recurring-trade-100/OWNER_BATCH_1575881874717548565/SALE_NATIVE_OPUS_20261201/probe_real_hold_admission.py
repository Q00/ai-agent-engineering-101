"""Candidate real-install identity regression; isolated ephemeral fixture only.
A PASS here proves candidate identity preservation, NOT production sale deployment.
"""
from pathlib import Path
import sys,json,unittest,sqlite3
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import test_sale_service as S
import candidate_hold_maintenance as chm
from test_sale_service import ss,hm,agent_kit,KEY,REF,SHOP,URL
# The real parentbootstrap_helper also adds the original submission root for price_snapshot.
sys.path.append(str(S.sn.ROOT))

class ActualHoldAdmission(S.SaleService):
 test_a_default_hold_without_activation=None
 test_b_positive_then_duplicate_then_departure=None
 test_c_concurrent_duplicate_orders=None
 test_d_negatives_zero_sign=None
 test_e_rollback_other_process_closes_loaded_runtime=None
 def test_actual_install_contract_before_and_after_service_load(self):
  rec,rt=None,None
  self.assertNotEqual(self.root.resolve(),S.sn.ROOT.resolve())
  source=sqlite3.connect((S.sn.ROOT/chm.DB_REL).as_uri()+'?mode=ro',uri=True)
  try:ddl=source.execute("select sql from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone()[0]
  finally:source.close()
  path=self.root/chm.DB_REL;path.parent.mkdir(exist_ok=True)
  fixture=sqlite3.connect(path)
  try:fixture.execute(ddl);fixture.commit()
  finally:fixture.close()
  approval_path=self.root.parent/'parent_probe_hold_approval.json'
  a=chm.make_approval(self.root);a['parent_accepted']=True
  approval_path.write_text(json.dumps(a),encoding='utf-8')
  try:
   result=chm.install(agent_kit,self.root,approval_path)
   self.assertTrue(result['installed'],result);rec=chm._INSTALL
   ctx={'signer':self.signer,'market':self.market.url,'name':SHOP,'shop_url':URL,
        'tokens':{'shop':self.token},'addresses':{'shop':self.wallet.address}}
   box=agent_kit.Toolbox(self.root,ctx)
   before=chm.install_ready(self.root)
   self.assertTrue(before,'Real HOLD installation must be admitted before the service changes dispatch')
   ss._wj(self.sd/'SALE_SERVICE_ACTIVATION.json',self.activation())
   rt=ss.SaleRuntime(box,agent_kit.Toolbox,self.root,self.sd,'fixture',
                     clock=lambda:type(self).now,shop=SHOP,authority_key=KEY,hold_ext=chm)
   REF['rt']=rt;self.assertEqual(rt.load(),[])
   after=chm.install_ready(self.root)
   self.assertTrue(after,'REGRESSION: real HOLD install identity must survive SaleRuntime.load (official extension mode)')
   print(json.dumps({'probe':'actual_HOLD_install_then_existing_sale_load','hold_ready_before':before,
                    'hold_ready_after':after,'identity_preserved':after,
                    'ephemeral_fixture_only':True,'live_state_changed':False}))
  finally:
   if rt is not None:rt.close('probe_cleanup')
   if rec is not None:chm._rollback(rec);chm._INSTALL=None

if __name__=='__main__':unittest.main()
