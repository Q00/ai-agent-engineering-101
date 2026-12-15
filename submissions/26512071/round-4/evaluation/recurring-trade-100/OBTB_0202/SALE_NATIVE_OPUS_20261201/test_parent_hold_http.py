"""Parent real-install HTTP boundary; ephemeral wallets, loopback market, original SDK/forge runner.
The user's financial database is opened READ ONLY solely to copy table DDL into the disposable fixture.
"""
from pathlib import Path
import json,sqlite3,sys,time,urllib.request,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import test_hold_identity_dispatch as I
from test_hold_identity_dispatch import S,ss,chm,agent_kit,SHOP,URL

class ParentHoldHTTP(I.HoldIdentityDispatch):
 test_identity_dispatch_and_negatives=None
 def run_tool(self,fn,clock=None):
  # Do NOT replace Signer.do: the real HOLD verifier pins its exact identity.
  # Observe the original callable with Python's profiler instead.
  import threading
  original_do=chm.original_sdk_do()
  orig_run=agent_kit.subprocess.run
  old_profile=threading.getprofile()
  def observe(frame,event,arg):
   if event=='call' and original_do is not None and frame.f_code is original_do.__code__:
    self.signs.append((frame.f_locals.get('req') or {}).get('op'))
  def run(argv,**kw):
   if clock is not None and str(argv[2]).endswith('forge_runner.py'):
    boot=('import sys,time,runpy;_r=time.time;time.time=lambda:_r()+%r;sys.argv=sys.argv[1:];'
          'sys.path.insert(0,__import__("os").path.dirname(sys.argv[0]));'
          'runpy.run_path(sys.argv[0],run_name="__main__")')%(clock-time.time())
    argv=[argv[0],'-I','-c',boot]+list(argv[2:])
   return orig_run(argv,**kw)
  threading.setprofile_all_threads(observe)
  try:
   with patch.object(agent_kit.subprocess,'run',run):return fn()
  finally:threading.setprofile_all_threads(old_profile)
 def fixture_db(self):
  live=S.sn.ROOT/'.kit/recurring_trade_100_v1.sqlite3'
  c=sqlite3.connect(live.as_uri()+'?mode=ro',uri=True)
  try:ddl=c.execute("select sql from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone()[0]
  finally:c.close()
  p=self.root/chm.DB_REL;p.parent.mkdir(exist_ok=True)
  self.assertNotEqual(self.root.resolve(),S.sn.ROOT.resolve())
  c=sqlite3.connect(p)
  try:c.execute('drop table if exists batch_hold_receipts');c.execute(ddl);c.commit()
  finally:c.close()
  return p
 def begin_actual(self):
  self.fixture_db()
  _,rec,box=self._install()
  rt=self._rt(box)
  self.assertTrue(chm.install_ready(self.root))
  self.assertEqual(rt.load(),[])
  self.assertTrue(chm.install_ready(self.root))
  port=S.free_port();self.box,self.rt,self.mind,self.app_url=box,rt,S.Mind(),'http://127.0.0.1:%d/'%port
  agent_kit.serve(ss.service_app(agent_kit.agent_app,self.root,SHOP,self.mind,box,[self.app_url],rt),port)
  for _ in range(100):
   try:urllib.request.urlopen(self.app_url+'.well-known/agent-card.json',timeout=2).read();break
   except OSError:time.sleep(.05)
  else:raise AssertionError('loopback app did not listen')
  return rec,rt,box
 def test_actual_installer_http_native_signer_and_rollback(self):
  rec=rt=None
  try:
   rec,rt,box=self.begin_actual()
   funcs={k:box.__dict__[k]for k in ('run','call','forge','handler')}
   status,answer=self.sale({'sku':S.SKU});self.assertEqual(status,200)
   self.assert_jwt(answer)
   self.assertTrue(chm.install_ready(self.root))
   for k,v in funcs.items():self.assertIs(box.__dict__[k],v)
   claim=(self.sd/('CLAIM_%s.json'%S.UNIT)).read_bytes()
   journal=(self.sd/'SIGN_JOURNAL.jsonl').read_bytes()
   rt.close('parent_fixture_rollback')
   self.assertTrue(chm.install_ready(self.root));self.assertIsNone(box.handler('a2a'))
   self.assertEqual((self.sd/('CLAIM_%s.json'%S.UNIT)).read_bytes(),claim)
   self.assertEqual((self.sd/'SIGN_JOURNAL.jsonl').read_bytes(),journal)
   self.assertEqual(self.sale({'sku':S.SKU})[0],503)
  finally:
   if rt is not None:rt.close('cleanup')
   if rec is not None:chm._rollback(rec);chm._INSTALL=None
 def seed_held(self):
  import hashlib
  u=S.original.real_unit();facts=json.dumps(u,sort_keys=True);cert=json.dumps(u['cert'],sort_keys=True)
  values={'id':1,'unit_id':1,'decision_id':'fixture-decision','unit_index':1,'sku':S.SKU,
          'quote_id':'q-fixture-held','tx_hash':'0x'+'1'*64,'state':'held_pending_registration','ready':0,
          'acquisition_mode':'hold_pending_registration','facts':facts,'facts_sha256':hashlib.sha256(facts.encode()).hexdigest(),
          'cert':cert,'cert_sha256':hashlib.sha256(cert.encode()).hexdigest(),'approval':'{}',
          'approval_sha256':hashlib.sha256(b'{}').hexdigest(),'catalog_snapshot_sha256':'0'*64,'recorded':self.clock}
  c=sqlite3.connect(self.root/chm.DB_REL)
  try:
   cols=[r[1]for r in c.execute('pragma table_info(batch_hold_receipts)')]
   self.assertEqual(set(cols),set(values))
   c.execute('insert into batch_hold_receipts('+','.join(cols)+') values('+','.join('?'for _ in cols)+')',[values[k]for k in cols]);c.commit()
  finally:c.close()
 def test_actual_held_row_removes_card_and_prevents_signing(self):
  rec=rt=None
  try:
   rec,rt,box=self.begin_actual();self.seed_held()
   self.assertTrue(chm.legacy_unit_held(self.root,S.UNIT))
   self.assertTrue(chm.install_ready(self.root))
   card=json.loads(urllib.request.urlopen(self.app_url+'.well-known/agent-card.json').read())
   self.assertEqual(card.get('products'),[])
   self.assertEqual(self.sale({'sku':S.SKU})[0],503)
   self.assertEqual(self.signs,[])
   self.assertFalse((self.sd/'SIGN_JOURNAL.jsonl').exists())
  finally:
   if rt is not None:rt.close('cleanup')
   if rec is not None:chm._rollback(rec);chm._INSTALL=None
 def test_missing_held_database_fails_closed(self):
  self.fixture_db();(self.root/chm.DB_REL).unlink()
  self.assertTrue(chm.legacy_unit_held(self.root,S.UNIT))
 def test_missing_phase_authority_zero_sign(self):
  rec=rt=None
  try:
   rec,rt,box=self.begin_actual();(self.sd/'SALE_SERVICE_ACTIVATION.json').unlink()
   self.assertEqual(self.sale({'sku':S.SKU})[0],503)
   self.assertTrue(chm.install_ready(self.root));self.assertEqual(self.signs,[])
   self.assertFalse((self.sd/'SIGN_JOURNAL.jsonl').exists())
  finally:
   if rt is not None:rt.close('cleanup')
   if rec is not None:chm._rollback(rec);chm._INSTALL=None
 def test_phase_source_drift_zero_sign(self):
  rec=rt=None
  try:
   rec,rt,box=self.begin_actual()
   with patch.object(ss,'source_closure_sha',return_value='0'*64):
    self.assertEqual(self.sale({'sku':S.SKU})[0],503)
   self.assertTrue(chm.install_ready(self.root));self.assertEqual(self.signs,[])
   self.assertFalse((self.sd/'SIGN_JOURNAL.jsonl').exists())
  finally:
   if rt is not None:rt.close('cleanup')
   if rec is not None:chm._rollback(rec);chm._INSTALL=None
 def test_foreign_grant_and_pay_ops_zero_sign_and_zero_rpc(self):
  import threading
  rec=rt=None
  try:
   rec,rt,box=self.begin_actual();holder={}
   def foreign():holder['cap']=self.signer.grant(S.sn.TOOL,{'wallet':['sign_jwt','pay','sign'],'identity':['shop']},30)
   def requests():
    t=threading.Thread(target=foreign);t.start();t.join()
    for op in ('sign_jwt','pay','sign','pay_x402'):
     request={'cap':holder['cap'],'op':op,'role':'shop','payload':{},'to':S.sn.MARKET_PUBKEY,'wei':1,'data':''}
     req=urllib.request.Request(self.signer.url,data=json.dumps(request).encode())
     with urllib.request.urlopen(req,timeout=5)as response:v=json.load(response)
     self.assertEqual(set(v),{'error'})
   with patch.object(S.maroo,'rpc',side_effect=AssertionError('no RPC authorized in this test'))as rpc:
    self.run_tool(requests,self.clock);self.assertEqual(rpc.call_count,0)
   self.assertTrue(chm.install_ready(self.root));self.assertEqual(self.signs,[])
   self.assertFalse((self.sd/'SIGN_JOURNAL.jsonl').exists())
  finally:
   if rt is not None:rt.close('cleanup')
   if rec is not None:chm._rollback(rec);chm._INSTALL=None
 def test_candidate_paths_work_under_installed_module_filename(self):
  import tempfile,importlib.util
  with tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')as td:
   directory=Path(td)/'owned_batch';directory.mkdir()
   file=directory/'hold_maintenance.py';file.write_bytes(Path(chm.__file__).read_bytes())
   spec=importlib.util.spec_from_file_location('isolated_installed_hold_path_probe',file)
   module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
   self.assertEqual(module.HERE,directory)
   self.assertEqual(module.SALE_SERVICE_FILE,directory/'SALE_NATIVE_OPUS_20261201/sale_service.py')
 def test_original_sdk_pointer_survives_reviewed_alias_replacement(self):
  rec=rt=None
  try:
   self.fixture_db();_,rec,box=self._install()
   ptr=[fn for obj,attr,fn in rec['originals']if attr=='do'][0]
   alias=type('ReviewedFixtureSignerAlias',(agent_kit.Signer,),{})
   with patch.object(agent_kit,'Signer',alias):
    self.assertTrue(chm.install_ready(self.root))
    self.assertIs(chm.original_sdk_do(),ptr)
  finally:
   if rec is not None:chm._rollback(rec);chm._INSTALL=None

if __name__=='__main__':unittest.main()
