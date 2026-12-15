import ast,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
class DiscountScope(unittest.TestCase):
 def test_generation_exception_is_narrow_and_live_acceptance_still_required(self):
  tree=ast.parse((ROOT/'market_runtime.py').read_text(encoding='utf-8'));ns={}
  for n in tree.body:
   if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='CUSTOMER_DISCOUNT_OWNER_NOTE'for t in n.targets):exec(compile(ast.Module(body=[n],type_ignores=[]),'actual-discount-scope','exec'),ns)
  self.assertIn('CUSTOMER_DISCOUNT_OWNER_NOTE',ns)
  v=ns['CUSTOMER_DISCOUNT_OWNER_NOTE'];self.assertIn('1575374975706075288',v);self.assertIn('ONLY G02f9f99c',v);self.assertIn('generation and isolated tests',v);self.assertIn('accepted=false',v);self.assertIn('no below-cost',v)
if __name__=='__main__':unittest.main()
