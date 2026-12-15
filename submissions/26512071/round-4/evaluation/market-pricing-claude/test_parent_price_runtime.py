"""Parent actual-runtime hook metadata / truthful publisher result regressions."""
import ast, pathlib, sys, types, unittest
from unittest.mock import patch
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]
import test_price_consumers as C
import price_refresh_hook as hook

class RuntimeAlias(unittest.TestCase):
    def test_actual_context_shop_aliases_reach_eligibility_firewall(self):
        tree = ast.parse((ROOT/'market_runtime.py').read_text(encoding='utf-8'))
        cls = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name=='DeskToolbox')
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name=='call')
        class Base:
            def call(self, name, args): return {'ok': True}
        seen=[]
        fakehook=types.SimpleNamespace(maybe_refresh=lambda root, call, aliases, **kw: seen.append(aliases))
        ns={'Base':Base,'kit':types.SimpleNamespace(log=lambda *a:None),
            'customer_desk':types.SimpleNamespace(NAME='desk',RETIRED=()),'RETIRED_MAINTENANCE':()}
        newcls=ast.ClassDef(name='UnderTest',bases=[ast.Name(id='Base',ctx=ast.Load())],keywords=[],body=[method],decorator_list=[])
        exec(compile(ast.fix_missing_locations(ast.Module(body=[newcls],type_ignores=[])),'actual-runtime-method','exec'),ns)
        obj=ns['UnderTest']();obj.root='fixture';obj.ctx={'name':'owned-shop','shop_url':'https://own.example'}
        with patch.dict(sys.modules, {'price_refresh_hook':fakehook}): obj.call('safe-read',{})
        self.assertEqual(len(seen),1)
        self.assertIn('https://own.example',seen[0])
        self.assertIn('owned-shop',seen[0])

class PublishStatus(C.Hook):
    def test_tool_transport_ok_but_publisher_rejection_is_not_success(self):
        self.activate();logs=[]
        def call(name,args):
            if name==hook.PUBLISHER:return {'ok':True,'result':{'ok':False,'error':'source_mismatch'}}
            return self.call_tool(name,args)
        out=hook.maybe_refresh(self.root,call,fetch=self.fetch(),background=False,log=logs.append)
        self.assertEqual(out,'accepted')
        self.assertTrue(any('card publish failed' in line for line in logs),logs)
if __name__=='__main__':unittest.main()
