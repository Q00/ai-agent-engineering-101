"""Offline acceptance for the staged Claude gas candidate plus explicit Hermes contract corrections.
Run ONLY in the reversible parent candidate-swap harness. No live network or production ledger writes.
"""
from pathlib import Path
import sys,os,tempfile,contextlib,unittest
HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE))
import test_hold_run_approved_sdk as S
ob,dt=S.ob,S.dt

@contextlib.contextmanager
def receipt_root():
 t=tempfile.TemporaryDirectory(dir=HERE);p=Path(t.name)
 try:yield p
 finally:
  for f in p.rglob('*'):
   if f.is_file():f.chmod(0o600)
  t.cleanup()

@unittest.skipUnless(hasattr(ob,'_gas_preflight'),'candidate is deliberately not deployed')
class ReceiptTests(unittest.TestCase):
 def test_same_clock_identical_receipt_is_idempotent(self):
  g=ob.nt.grc
  with receipt_root() as d:
   p,h=g.write('before_sign','reserved_exceeded',root=d,clock=lambda:123,value=1)
   body=p.read_bytes();p2,h2=g.write('before_sign','reserved_exceeded',root=d,clock=lambda:123,value=1)
   self.assertEqual((p,h),(p2,h2));self.assertEqual(p.read_bytes(),body);self.assertTrue(g.verify(p))
 def test_partial_receipt_is_not_repaired(self):
  g=ob.nt.grc
  with receipt_root() as d:
   p,_=g.write('before_sign','reserved_exceeded',root=d,clock=lambda:123,value=1)
   side=p.with_suffix('.json.sha256');side.chmod(0o600);side.unlink()
   with self.assertRaises(g.ReceiptError):g.write('before_sign','reserved_exceeded',root=d,clock=lambda:123,value=1)
   self.assertFalse(side.exists())
 def test_tampered_body_is_not_overwritten(self):
  g=ob.nt.grc
  with receipt_root() as d:
   p,_=g.write('before_sign','reserved_exceeded',root=d,clock=lambda:123,value=1)
   p.chmod(0o600);p.write_bytes(b'corrupted')
   with self.assertRaises(g.ReceiptError):g.write('before_sign','reserved_exceeded',root=d,clock=lambda:123,value=1)
   self.assertEqual(p.read_bytes(),b'corrupted')

@unittest.skipUnless(hasattr(ob,'_gas_preflight'),'candidate is deliberately not deployed')
class NativeIntegration(S.Run):
 def setUp(self):
  super().setUp()
  self.real_verified=[]
 def test_historical_gas_rejects_cross_module_before_admission(self):
  import native_transport as native
  self.assertIsNot(native,ob.nt)
  old=self.rpc
  def rpc(method,*args,**kw):
   if method=='eth_estimateGas':return hex(94575)
   if method=='eth_gasPrice':return hex(9000000000000)
   return old(method,*args,**kw)
  self.rpc=rpc
  nonce,cap=self.capture();self.approval(nonce,cap,gas_reserve_credits=100,max_gas_wei=10**17)
  with self.assertRaisesRegex(ob.Halt,'gas_preflight:gas_bound_above_max_gas_wei'):
   self.run_hold(nonce)
  self.assertEqual(self.broadcasts,[])
  self.assertFalse(any(x[0]=='Signer.do' for x in self.calls))
  with contextlib.closing(self.con()) as c:
   for table in ('batch_units','batch_tx_intents','batch_hold_receipts'):
    self.assertEqual(c.execute('select count(*) from '+table).fetchone()[0],0)
 def test_real_sdk_two_units_and_shop_address_adapter(self):
  nonce,cap=self.capture();self.approval(nonce,cap)
  receipts,market=self.run_hold(nonce,maint='real')
  self.assertEqual(len(receipts),2);self.assertEqual(len(self.broadcasts),2)
  with contextlib.closing(self.con()) as c:
   self.assertEqual(c.execute('select count(*) from batch_hold_receipts where ready=0').fetchone()[0],2)

if __name__=='__main__':unittest.main()
