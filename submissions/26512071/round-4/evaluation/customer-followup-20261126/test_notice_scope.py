import ast,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
class Scope(unittest.TestCase):
 def test_actual_context_has_narrow_new_owner_exception(self):
  tree=ast.parse((ROOT/'market_runtime.py').read_text(encoding='utf-8'));ns={}
  for n in tree.body:
   if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='FORUM_ENGAGEMENT_NOTE'for t in n.targets):exec(compile(ast.Module(body=[n],type_ignores=[]),'actual-owner-note','exec'),ns)
  v=ns['FORUM_ENGAGEMENT_NOTE'];self.assertIn('1575374975706075288',v);self.assertIn('restock_notice_once',v);self.assertIn('Gee21123c',v);self.assertIn('one factual',v);self.assertIn('no new financial authority',v)
if __name__=='__main__':unittest.main()
