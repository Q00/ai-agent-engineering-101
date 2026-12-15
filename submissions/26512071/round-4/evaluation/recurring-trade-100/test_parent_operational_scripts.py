import contextlib,importlib.util,io,json,pathlib,shutil,sys,tempfile,types,unittest
HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT))
import recurring_trade_guard as rg,recurring_trade_runtime as rt

def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
class OperationalScripts(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(dir=HERE);self.addCleanup(self.t.cleanup);self.root=pathlib.Path(self.t.name);self.h=self.root/'evaluation/recurring-trade-100';self.h.mkdir(parents=True)
 def test_activation_missing_release_does_not_write(self):
  a=module('apply_fixture',HERE/'ACTIVATE_URGENT.py');a.ROOT=self.root;a.HERE=self.h
  with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(a.main(),1)
  self.assertFalse((self.h/'PARENT_ACTIVATION_C.json').exists())
 def test_exact_release_activation_uses_existing_init_and_preserves_cap(self):
  a=module('apply_fixture',HERE/'ACTIVATE_URGENT.py');a.ROOT=self.root;a.HERE=self.h
  for path in a.REQUIRED:
   p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy(ROOT/path,p)
  shutil.copy(HERE/'OWNER_APPROVAL.json',self.h/'OWNER_APPROVAL.json');l=rg.RecurringLedger(self.root);l.initialize();init=l.init_id();(self.h/'PARENT_PROVISIONED.json').write_text(json.dumps({'init_id':init}))
  files={p:a.sha(self.root/p)for p in a.REQUIRED};(self.h/'PARENT_RELEASE_URGENT.json').write_text(json.dumps({'accepted':True,'files':files}))
  with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(a.main(),0)
  self.assertIsNotNone(rt.load_activation(self.root));self.assertEqual(l.init_id(),init);self.assertEqual(l.snapshot()['spent_wei'],0);self.assertEqual(l.snapshot()['remaining_wei'],rg.CAP_WEI)
  sys.path.insert(0,str(ROOT.parents[2]/'scripts/round4'))
  import agent_kit,maroo,gas_budget_guard
  factory=rt.signer(gas_budget_guard.guarded_signer(agent_kit.Signer),agent_kit.Signer)
  signer=factory({'shop':maroo.Wallet.generate()},self.root)
  try:self.assertTrue(signer.recurring_guard);self.assertEqual(signer.recurring_ledger.init_id(),init)
  finally:signer.http.shutdown();signer.http.server_close()
 def consumer(self):
  c=module('consumer_fixture',HERE/'RECURRING_CONSUMER.py');c.HERE=self.h;c.LOCK=self.h/'lock';c.LAST=self.h/'last.json';c.RUNS=self.h/'runs';c.window_state=lambda:(True,None);c.subprocess=types.SimpleNamespace(run=lambda *a,**k:(_ for _ in()).throw(AssertionError('no real process')),TimeoutExpired=__import__('subprocess').TimeoutExpired);return c
 def test_closed_window_is_silent_and_never_calls_subprocess(self):
  c=self.consumer();c.window_state=lambda:(False,None);out=io.StringIO()
  with contextlib.redirect_stdout(out):self.assertEqual(c.main([]),0)
  self.assertEqual(out.getvalue(),'');self.assertFalse(c.LAST.exists())
 def test_not_activated_is_silent_and_never_calls_subprocess(self):
  c=self.consumer();out=io.StringIO()
  with contextlib.redirect_stdout(out):self.assertEqual(c.main([]),0)
  self.assertEqual(out.getvalue(),'');self.assertFalse(c.LAST.exists())
 def test_open_dryrun_and_live_lock_do_not_call_model(self):
  c=self.consumer();(self.h/'PARENT_ACTIVATION_C.json').write_text(json.dumps({'accepted':True}));out=io.StringIO()
  with contextlib.redirect_stdout(out):self.assertEqual(c.main(['--dry-run']),0)
  self.assertTrue(json.loads(out.getvalue())['eligible']);self.assertFalse(c.LAST.exists());c.LOCK.write_text('fixture owned')
  with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(c.main([]),0)
  self.assertTrue(c.LOCK.exists())
if __name__=='__main__':unittest.main()
