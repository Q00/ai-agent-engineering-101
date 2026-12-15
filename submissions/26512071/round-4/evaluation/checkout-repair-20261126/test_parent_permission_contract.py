import hashlib,importlib.util,json,os,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[2];HERE=pathlib.Path(__file__).resolve().parent
SDK=ROOT.parents[2]/'scripts/round4/forge_runner.py'
spec=importlib.util.spec_from_file_location('real_permission_parser_parent',SDK);sdk=importlib.util.module_from_spec(spec);spec.loader.exec_module(sdk)
class NativePermissionContract(unittest.TestCase):
 def test_checkout_has_exact_journal_and_only_jwt_authority_without_changing_business_source(self):
  path=pathlib.Path(os.environ.get('PARENT_PERMISSION_PATH',str(ROOT/'tools/generic_sku_checkout/permission.yml')))
  p=sdk.parse_permission(path.read_text(encoding='utf-8'))['permission']
  expected={f'demand_checkout_records/{sku}.json{suffix}' for sku in ['Ge7c7a1f6','Gee21123c','Gfb75cab6'] for suffix in ['', '.tmp','.lock']}
  self.assertEqual(set(p.get('write',[])),expected,'actual worker must be allowed exactly the three registered journals and their temp/lock paths')
  self.assertEqual(p.get('wallet'),['sign_jwt']);self.assertEqual(p.get('identity'),['shop']);self.assertEqual(p.get('pay_limit'),0);self.assertEqual(p.get('network'),['market.ourolabs.ai']);self.assertFalse(p.get('exec'))
  before={k.replace('\\','/'):v for k,v in json.loads((HERE/'PARENT_BEFORE_HASHES.json').read_text()).items()}
  self.assertEqual(hashlib.sha256((ROOT/'tools/generic_sku_checkout/logic.py').read_bytes()).hexdigest(),before['tools/generic_sku_checkout/logic.py'])
if __name__=='__main__':unittest.main()
