"""Outer migration/start tests for the Parent-only activation executor. Disposable mirror Root in scratch, real frozen
producer + original reader + SDK Model.complete over fake HTTP (reusing test_native_candidate_evidence fixtures)."""
import importlib.util,json,secrets,shutil,sys,types,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parent)]
import sale_activation as sa
import sale_service as ss
import test_native_candidate_evidence as tnce

class Activation(unittest.TestCase):
 setUp0=tnce.EvidenceTests.setUp;tearDown=tnce.EvidenceTests.tearDown
 run_model=tnce.EvidenceTests.run_model;model_http=tnce.EvidenceTests.model_http;inventory_http=tnce.EvidenceTests.inventory_http
 def setUp(self):
  self.setUp0()
  for nm in('price_reader.py',sa.ss.sn.REGISTRY,sa.HMC_INSTALLED,*[f for f in sa.ev.reader.CLOSURE.values()if f!=sa.ev.ps.BOUNDS]):
   (self.root/nm).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(sa.ev.ROOT/nm,self.root/nm)  # genuine Root layout mirror (incl. original installed D/hold_maintenance.py)
  self.key=secrets.token_bytes(32);self.out=self.base/'plans'
 def seal(self):
  code,value=self.run_model();self.assertEqual(code,200,value)
  return self.cfg.out_dir/'sealed'/(value['nonce']+'.json')
 def prep(self,sealed=None,**kw):
  return sa.prepare(self.cfg,sealed or self.seal(),self.ctx,self.inv,kw.get('now',self.now),self.key,1,self.out)
 def snap(self):return {nm:sa._sha(self.root/nm)for nm in(*sa.READER_FILES,sa.HMC_INSTALLED)}
 def refuses(self,fn,why):
  with self.assertRaises(sa.Refuse)as c:fn()
  self.assertTrue(str(c.exception).startswith(why),str(c.exception))

 def test_executor_exists_with_prepare_apply_start_rollback(self):
  for name in('prepare','apply','recover','start','rollback','main'):self.assertTrue(callable(getattr(sa,name,None)),name)

 def test_prepare_apply_adopts_reader_data_and_installed_hmc_identical_p(self):
  p,plan=self.prep();a=plan['activation']
  self.assertEqual(a['price'],15000);self.assertLessEqual(a['not_after'],a['price_source']['seal_ttl'])
  self.assertEqual(ss.validate_activation(a,'fixture',self.now),[])
  self.assertEqual(ss.verify_authority(a,self.key,ss.binding(self.root,self.wallet.address,self.ctx['shop_url'],self.ctx['market'],1)),[])
  self.assertEqual(ss.verify_authority(a,self.key,ss.binding(self.root,'0x'+'1'*40,self.ctx['shop_url'],self.ctx['market'],1)),['authority_bind'])
  actp=sa.apply(p,self.key,self.now)
  price,src=ss.provide_price(self.root,ss.SKU,ss.UNIT,ss.GRADE,self.now,'fixture')  # ORIGINAL reader on adopted mirror Root
  self.assertEqual((price,src['proposal_sha256']),(15000,a['price_source']['proposal_sha256']))
  inst=self.root/sa.HMC_INSTALLED  # actual launcher import location D/hold_maintenance.py (Claude Code fix: was round Root)
  self.assertEqual(sa._sha(inst),sa._sha(sa.HMC_CANDIDATE));self.assertFalse((self.root/'hold_maintenance.py').exists())
  spec=importlib.util.spec_from_file_location('hmc_installed_probe',inst);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  self.assertEqual(m.HERE,inst.parent.resolve())  # installed-filename constant resolves to D, not round Root
  self.assertNotEqual(m.HERE,self.root.resolve())
  for f in('bootstrap_intact','install_ready','resolve_sdk_signer','install'):self.assertTrue(callable(getattr(m,f,None)),f)
  self.assertEqual(json.loads(actp.read_bytes()),a);self.assertFalse((self.root/sa.LOCK).exists())
  self.refuses(lambda:sa.apply(p,self.key,self.now),'duplicate_apply')

 def test_duplicate_plan_rejected(self):
  s=self.seal();self.prep(s);self.refuses(lambda:self.prep(s),'duplicate_activation_plan')

 def test_expired_selection_rejected_sign0(self):
  s=self.seal();body=sa.n.verify_sealed(s,self.cfg);self.refuses(lambda:self.prep(s,now=body['ttl_expires_at']),'seal_expired')
  self.assertFalse(self.out.exists())

 def test_hold_selection_and_tampered_seal_rejected(self):
  self.choice='HOLD';s=self.seal();self.refuses(lambda:self.prep(s),'seal_not_selected')
  m=json.loads(s.read_bytes());m['body']['outcome']='selected_native_p';m['body']['selected_price']=15000;s.write_text(json.dumps(m))
  self.refuses(lambda:self.prep(s),'seal_seal_invalid')

 def test_wrong_context_wallet_rejected(self):
  s=self.seal();self.ctx=dict(self.ctx,wallet=tnce.maroo.Wallet.generate().address);self.refuses(lambda:self.prep(s),'native_stage_')

 def test_price_drift_in_stage_rejected_before_plan(self):
  s=self.seal();p=self.stage/sa.ev.ps.PROPOSAL;v=sa.ev.load(p);v['raw_native_output']['prices'][ss.SKU]['price']=15001
  sa.ev.ps.atomic_write(str(p),v);self.refuses(lambda:self.prep(s),'native_stage_')

 def test_source_tamper_after_prepare_rejected_root_unchanged(self):
  p,plan=self.prep();before=self.snap()
  (self.stage/sa.ev.ps.PROPOSAL).write_bytes((self.stage/sa.ev.ps.PROPOSAL).read_bytes()+b' ')
  self.refuses(lambda:sa.apply(p,self.key,self.now),'adopt_source_tamper');self.assertEqual(self.snap(),before)

 def test_root_preimage_mismatch_rejected(self):
  p,plan=self.prep();(self.root/sa.HMC_INSTALLED).write_text('# drift');before=self.snap()
  self.refuses(lambda:sa.apply(p,self.key,self.now),'root_preimage_mismatch');self.assertEqual(self.snap(),before)

 def test_concurrent_lock_never_taken_over(self):
  p,plan=self.prep();(self.root/sa.LOCK).write_text('{"activation_id":"foreign"}');before=self.snap()
  self.refuses(lambda:sa.apply(p,self.key,self.now),'adoption_lock_held_no_takeover')
  self.assertTrue((self.root/sa.LOCK).exists())
  self.assertEqual((self.root/sa.LOCK).read_text(),'{"activation_id":"foreign"}');self.assertEqual(self.snap(),before)

 def test_reader_source_drift_in_root_rejected(self):
  s=self.seal();r=self.root/'price_reader.py';r.write_bytes(r.read_bytes()+b'#drift');self.refuses(lambda:self.prep(s),'closure_source_differs_from_root')

 def test_missing_root_registry_is_unavailable_not_empty(self):
  s=self.seal();(self.root/sa.ss.sn.REGISTRY).unlink();self.refuses(lambda:self.prep(s),'root_checkout_registry_unavailable')

 def test_registry_drift_after_prepare_rejected(self):
  p,plan=self.prep();r=self.root/sa.ss.sn.REGISTRY;r.write_bytes(r.read_bytes()+b' ');before=self.snap()
  self.refuses(lambda:sa.apply(p,self.key,self.now),'pinned_root_source_drift');self.assertEqual(self.snap(),before)

 def test_plan_expired_and_mac_rejected(self):
  p,plan=self.prep();self.refuses(lambda:sa.apply(p,self.key,plan['not_after']),'plan_expired')
  self.refuses(lambda:sa.apply(p,b'z'*32,self.now),'plan_mac_authority_key_invalid')
  self.refuses(lambda:sa.apply(p,secrets.token_bytes(32),self.now),'plan_mac')
  for weak in(b'',self.key[:31],bytes(range(4))*8,'s'*40):
   self.refuses(lambda:sa.load_plan(p,weak),'plan_mac_authority_key_invalid')
   self.refuses(lambda:sa.recover(p,weak),'plan_mac_authority_key_invalid')

 def test_ordinary_failure_mid_adoption_restores(self):
  p,plan=self.prep();before=self.snap()
  def boom(i,nm):
   if i==2:raise RuntimeError('disk')
  with self.assertRaises(RuntimeError):sa.apply(p,self.key,self.now,_fault=boom)
  self.assertEqual(self.snap(),before);self.assertFalse((self.root/sa.LOCK).exists())

 def test_crash_mid_adoption_blocks_until_recover(self):
  p,plan=self.prep();before=self.snap()
  def crash(i,nm):
   if i==2:raise sa.SimulatedCrash()
  with self.assertRaises(sa.SimulatedCrash):sa.apply(p,self.key,self.now,_fault=crash)
  self.assertNotEqual(self.snap(),before);self.assertTrue((self.root/sa.LOCK).exists())
  self.refuses(lambda:sa.apply(p,self.key,self.now),'duplicate_apply_or_interrupted')
  self.assertEqual(sa.recover(p,self.key),'restored');self.assertEqual(self.snap(),before);self.assertFalse((self.root/sa.LOCK).exists())

 def test_plan_rebound_to_production_root_requires_barrier_and_valid_binding(self):
  p,plan=self.prep()
  forged=dict(plan,root=str(ss.sn.ROOT.resolve()),mode='production')  # re-MACed with the real key: binding must still fail
  q=self.out/'forged.json';q.write_text(json.dumps({'body':forged,'hmac':sa._mac(self.key,forged)}))
  self.refuses(lambda:sa.load_plan(q,self.key),'plan_activation_binding')
  self.refuses(lambda:sa._barrier_for(dict(plan,mode='production'),lambda s:None),'production_requires_parent_barrier')

 def test_recover_refuses_journal_not_matching_signed_plan(self):
  p,plan=self.prep()
  def crash(i,nm):
   if i==2:raise sa.SimulatedCrash()
  with self.assertRaises(sa.SimulatedCrash):sa.apply(p,self.key,self.now,_fault=crash)
  jp=self.out/('APPLY_%s.journal.json'%plan['activation_id']);j=json.loads(jp.read_text())
  nm=sa.ev.ps.BOUNDS;j['files'][nm]['sha']='f'*64;jp.write_text(json.dumps(j));mid=self.snap()
  self.refuses(lambda:sa.recover(p,self.key),'journal_plan_mismatch');self.assertEqual(self.snap(),mid)

 def test_foreign_writer_conflict_keeps_lock_and_journal(self):
  p,plan=self.prep();target=self.root/sa.ev.ps.BOUNDS
  def w(i,nm):
   if i==1:target.write_bytes(b'foreign')
  self.refuses(lambda:sa.apply(p,self.key,self.now,_fault=w),'apply_failed_foreign_state_preserved')
  self.assertEqual(target.read_bytes(),b'foreign');self.assertTrue((self.root/sa.LOCK).exists())
  j=json.loads((self.out/('APPLY_%s.journal.json'%plan['activation_id'])).read_text());self.assertEqual(j['state'],'conflict_preserved')
  self.refuses(lambda:sa.apply(p,self.key,self.now),'duplicate_apply_or_interrupted')
  self.refuses(lambda:sa.recover(p,self.key),'nothing_to_recover');self.assertEqual(target.read_bytes(),b'foreign')

 def test_barrier_relay_exemption_is_exact_and_never_python(self):
  import checkout_barrier as cbar
  r=str(ss.sn.ROOT);own={'pid':1,'birth':1.0,'cmdline':'old actor','cwd':r}
  rows=[{'pid':10,'ppid':0,'name':'cloudflared.exe','birth':5.0,'cmdline':'cloudflared tunnel','cwd':r},
        {'pid':11,'ppid':0,'name':'python.exe','birth':6.0,'cmdline':'python x.py','cwd':r},
        {'pid':12,'ppid':0,'name':'cloudflared.exe','birth':7.0,'cmdline':'cloudflared tunnel','cwd':r}]
  census={'processes':rows,'self_pid':999}
  appr={'owned_actor':own,'signer_pid':None,'allowed_relays':[{'pid':10,'birth':5.0,'name':'cloudflared.exe'},{'pid':11,'birth':6.0,'name':'python.exe'},{'pid':12,'birth':7.5,'name':'cloudflared.exe'}]}
  self.assertEqual(sorted(sa.barrier_findings(census,appr,cbar)),['root_writer:11','root_writer:12'])
  self.assertEqual(len(sa.barrier_findings(census,dict(appr,allowed_relays=[]),cbar)),3)

 def test_production_start_refuses_undeployed_root_hmc_sign0(self):
  p,plan=self.prep();actp=sa.apply(p,self.key,self.now)
  args=types.SimpleNamespace(activation=str(actp),state_dir=str(ss.STATE_DIR),maintenance_approval=None,route_approval=None,scope_approval=None)
  rc,issues=sa.start(args,self.key);self.assertEqual(rc,4);self.assertIn('root_hold_phase_api_not_deployed',issues)

if __name__=='__main__':unittest.main()
