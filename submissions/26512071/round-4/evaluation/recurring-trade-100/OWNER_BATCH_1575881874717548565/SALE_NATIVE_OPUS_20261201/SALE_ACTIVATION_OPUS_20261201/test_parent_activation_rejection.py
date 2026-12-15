"""Independent Parent blockers. All writes stay inside existing disposable fixture Root."""
import json,subprocess,sys,unittest
from pathlib import Path
import test_sale_activation as author
import sale_activation as sa

class ParentAcceptance(author.Activation):
 def test_hmc_is_adopted_at_actual_launcher_import_location(self):
  target=self.root/'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/hold_maintenance.py'
  target.parent.mkdir(parents=True,exist_ok=True);target.write_text('# fixture original installed HOLD\n')
  p,plan=self.prep();sa.apply(p,self.key,self.now)
  self.assertEqual(sa._sha(target),sa._sha(sa.HMC_CANDIDATE),'actual launcher imports D/hold_maintenance.py, not round Root/hold_maintenance.py')

 def test_recovery_refuses_unexpected_foreign_postimage(self):
  p,plan=self.prep()
  def crash(i,nm):
   if i==2:raise sa.SimulatedCrash()
  with self.assertRaises(sa.SimulatedCrash):sa.apply(p,self.key,self.now,_fault=crash)
  target=self.root/sa.ev.ps.BOUNDS
  value=json.loads(target.read_text());value['foreign_writer_marker']='preserve'
  foreign=json.dumps(value).encode();target.write_bytes(foreign)
  with self.assertRaises(sa.Refuse):sa.recover(p,self.key)
  self.assertEqual(target.read_bytes(),foreign)

 def test_empty_authority_key_cannot_authenticate_a_plan(self):
  p,plan=self.prep()
  p.write_text(json.dumps({'body':plan,'hmac':sa._mac(b'',plan)}))
  with self.assertRaises(sa.Refuse):sa.load_plan(p,b'')

 def test_other_process_writer_during_apply_is_not_overwritten(self):
  p,plan=self.prep();target=self.root/sa.ev.ps.BOUNDS
  def other_writer(i,nm):
   if i==0:
    code='from pathlib import Path;Path('+repr(str(target))+').write_bytes(b"foreign-writer-during-adoption")'
    q=subprocess.run([sys.executable,'-I','-c',code],capture_output=True,timeout=15)
    self.assertEqual(q.returncode,0)
  with self.assertRaises(sa.Refuse):sa.apply(p,self.key,self.now,_fault=other_writer)
  self.assertEqual(target.read_bytes(),b'foreign-writer-during-adoption')

if __name__=='__main__':unittest.main()
