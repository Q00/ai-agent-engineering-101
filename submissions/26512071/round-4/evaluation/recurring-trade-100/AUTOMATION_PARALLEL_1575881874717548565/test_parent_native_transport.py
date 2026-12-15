"""Independent parent probes for real SDK metadata transport; no live operations."""
from pathlib import Path
import sys,unittest,json
S=Path(__file__).resolve().parent;R=S.parents[2]
sys.path[:0]=[str(S),str(R)]
sys.dont_write_bytecode=True
import automation_parallel as ap
class NativePermission(unittest.TestCase):
 def setUp(self):
  self.text=(R/'tools/generic_sku_checkout/permission.yml').read_text(encoding='utf-8')
  self.sku='Ge7c7a1f6'
 def test_actual_native_checkout_metadata_positive(self):
  self.assertEqual(ap.permission_problems(self.text,self.sku),[])
 def test_missing_lock(self):
  self.assertIn('checkout_tmp_lock_ungranted',ap.permission_problems(self.text.replace(', demand_checkout_records/'+self.sku+'.json.lock',''),self.sku))
 def test_missing_sign_jwt(self):
  self.assertIn('sign_jwt_capability_missing',ap.permission_problems(self.text.replace('wallet: [sign_jwt]','wallet: []'),self.sku))
 def test_pay_capability(self):
  self.assertIn('pay_capability_not_allowed',ap.permission_problems(self.text.replace('wallet: [sign_jwt]','wallet: [sign_jwt, pay]'),self.sku))
 def test_wrong_identity(self):
  self.assertIn('shop_identity_missing',ap.permission_problems(self.text.replace('identity: [shop]','identity: [buyer]'),self.sku))
 def test_duplicate_key(self):
  self.assertIn('permission_yaml_unparseable',ap.permission_problems(self.text.replace('  wallet:', '  identity: [shop]\n  wallet:'),self.sku))
class ReturnSchema(unittest.TestCase):
 def test_boolean_decision_identifier_refused(self):
  self.assertIn('type:decision_id',ap.validate_exec_result(ap.exec_result('hold',reason='fixture',decision_id=True)))
 def test_nullable_identifier_and_inert_positive(self):
  self.assertEqual(ap.validate_exec_result(ap.exec_result('test_ok',test=True)),[])
if __name__=='__main__':unittest.main(verbosity=2)
