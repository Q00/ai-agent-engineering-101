import json
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy
from mock_payment import Trade, Ledger, negotiate, load_mandate, route_payment, verify_contract
from verify_trade import replay

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.path=Path(self.tmp.name)/'trade.jsonl'; self.m=load_mandate()
    def make(self,seller='chanarun',budget=10000): return Trade(negotiate(seller,budget),self.m,self.path)
    def test_auto_settlement_refund_and_replay(self):
        t=self.make(); t.pay(); self.assertEqual(t.ledger.balances(),{'user':-10000,'seller':9700,'platform':300}); old=deepcopy(t.ledger.entries); t.refund(); self.assertEqual(t.ledger.entries[:3],old); self.assertEqual(t.ledger.balances(),dict.fromkeys(('user','seller','platform'),0)); self.assertEqual(replay(self.path)[t.id],'refunded')
    def test_confirm_approved(self):
        t=self.make(budget=12000); self.assertEqual(route_payment(t.wrapper,self.m),'confirm'); t.pay(True); self.assertEqual(replay(self.path)[t.id],'settled')
    def test_confirm_denied(self):
        t=self.make(budget=12000); t.pay(False); self.assertEqual(replay(self.path)[t.id],'cancelled'); self.assertEqual(t.ledger.entries,[])
    def test_confirm_without_human(self):
        t=self.make(budget=12000); self.assertRaises(ValueError,t.pay); self.assertEqual(t.ledger.entries,[])
    def test_untrusted(self): self.assertEqual(route_payment(negotiate('unknown')['contract'],self.m),'confirm')
    def test_blocked(self):
        t=self.make('blocked-shop'); t.pay(True); self.assertEqual(replay(self.path)[t.id],'cancelled'); self.assertEqual(t.ledger.entries,[])
    def test_tampered_contract(self):
        w=negotiate()['contract']; w['body']['offer']['total']=1; self.assertRaises(ValueError,verify_contract,w)
    def test_double_refund(self):
        t=self.make(); t.pay(); t.refund(); self.assertRaises(ValueError,t.refund)
    def test_double_payment(self):
        t=self.make(); t.pay(); self.assertRaises(ValueError,t.pay)
    def test_ledger_imbalance(self): self.assertRaises(ValueError,Ledger().post,'x',{'user':-10,'seller':9,'platform':0})
    def test_tampered_event(self):
        t=self.make(); t.pay(); rows=[json.loads(x) for x in self.path.read_text().splitlines()]; rows[-1]['event']['platform_auth_tag']='bad'; self.path.write_text('\n'.join(json.dumps(x) for x in rows)); self.assertRaises(ValueError,replay,self.path)
    def test_append_only_multiple_runs(self):
        t=self.make(); t.pay(); t.refund(); before=self.path.read_bytes(); u=self.make(); u.pay(); u.refund(); self.assertTrue(self.path.read_bytes().startswith(before)); self.assertEqual(len(replay(self.path)),2)
    def test_refund_before_payment(self): self.assertRaises(ValueError,self.make().refund)
if __name__=='__main__': unittest.main()
