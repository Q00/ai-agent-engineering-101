"""Synthetic-only negative, race and policy coverage for the new authority."""
from contextlib import closing
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'evaluation/gas-guard-opus')]
import test_slice3_integration as fixtures
from test_slice3_integration import FakeRpc, CAP, PADDED, PRICE, TO, PERM
from test_slice2_ledger import Recording, tx
import gas_budget_guard as g
import maroo

class KimchiScopeTests(unittest.TestCase):
    setUp=fixtures.IntegrationTests.setUp
    tearDown=fixtures.IntegrationTests.tearDown
    kit_for=fixtures.IntegrationTests.kit_for

    def rows(self):
        with closing(sqlite3.connect(self.signer.kimchi_ledger.path)) as con:
            return con.execute('select mandate,status,total_wei from intents').fetchall()

    def test_never_opens_original(self):
        self.signer.ledger.path.write_bytes(b'legacy sentinel')
        new,_=self.kit_for(g.KIMCHI_CONFIG.tool)
        new.pay(TO,1,'',role='shop')
        self.assertEqual(self.signer.ledger.path.read_bytes(),b'legacy sentinel')

    def test_overbudget_then_exact_boundary(self):
        new,_=self.kit_for(g.KIMCHI_CONFIG.tool)
        with self.assertRaises(PermissionError): new.pay(TO,CAP-PADDED*PRICE+1,'',role='shop')
        self.assertFalse(self.signer.kimchi_ledger.path.exists())
        self.assertEqual(self.rpc.raws,[])
        new.pay(TO,CAP-PADDED*PRICE,'',role='shop')
        self.assertEqual(self.rows(),[(g.KIMCHI_CONFIG.mandate,'signed',str(CAP))])

    def test_unknown_broadcast_no_retry(self):
        rpc=FakeRpc(send_error=RuntimeError('unknown'))
        cap=self.signer.grant(g.KIMCHI_CONFIG.tool,PERM,20)
        req=dict(cap=cap,op='pay',role='shop',to=TO,wei=1,data='')
        with patch.object(maroo,'rpc',rpc):
            with self.assertRaises(RuntimeError): self.signer.do(req)
            self.assertEqual(self.rows()[0][1],'signed')
            with self.assertRaises(PermissionError):
                self.signer.do(dict(req,cap=self.signer.grant(g.KIMCHI_CONFIG.tool,PERM,20)))
        self.assertEqual(rpc.calls.count('eth_sendRawTransaction'),1)

    def test_untrusted_selection_ignored_wrong_tool_role_denied(self):
        cap=self.signer.grant(g.KIMCHI_CONFIG.tool,PERM,20)
        self.signer.do(dict(cap=cap,op='pay',role='shop',to=TO,wei=1,data='',mandate=g.MANDATE_ID,
                            tool=g.TOOL,path=g.DB_NAME,cap_wei=10**30))
        self.assertFalse(self.signer.ledger.path.exists())
        self.assertEqual(self.rows()[0][0],g.KIMCHI_CONFIG.mandate)
        for tool,role in [('unknown','shop'),(g.KIMCHI_CONFIG.tool,'buyer')]:
            cap=self.signer.grant(tool,dict(PERM,identity=['shop','buyer']),20)
            with self.assertRaises(PermissionError):
                self.signer.do(dict(cap=cap,op='pay',role=role,to=TO,wei=1,data='',mandate=g.KIMCHI_CONFIG.mandate))
        self.assertEqual(len(self.rpc.raws),1)

    def test_trusted_test_scope_never_signs_or_pays(self):
        with self.signer.test_capabilities(True): cap=self.signer.grant(g.KIMCHI_CONFIG.tool,PERM,20)
        for op in ('sign','sign_jwt'):
            with self.assertRaises(PermissionError):
                self.signer.do(dict(cap=cap,op=op,role='shop',testing=False,obj={},payload={}))
        self.assertEqual(self.signer.do(dict(cap=cap,op='pay',role='shop',testing=False,to=TO,wei=1)),'0x'+'0'*64)
        self.assertFalse(self.signer.ledger.path.exists())
        self.assertFalse(self.signer.kimchi_ledger.path.exists())
        self.assertEqual(self.rpc.calls,[])

    def test_frozen_config_and_persisted_scope(self):
        cfg=g.KIMCHI_CONFIG
        with self.assertRaises(FrozenInstanceError): cfg.cap_wei=10**30
        for bad in (replace(cfg,sku='wrong'),replace(cfg,cap_wei=10**30)):
            with self.assertRaises(g.GuardRejected): g.Ledger(self.root,config=bad)
        new,_=self.kit_for(cfg.tool)
        new.pay(TO,1,'',role='shop')
        with closing(sqlite3.connect(self.signer.kimchi_ledger.path)) as con:
            self.assertEqual(con.execute('select scope from authority_scope').fetchone(),(cfg.scope,))
            for sql in ("update authority_scope set scope='wrong'",'delete from authority_scope',
                        "update authority set cap_wei='999'",'delete from intents'):
                with self.assertRaises(sqlite3.DatabaseError): con.execute(sql)

    def test_corrupt_existing_db_denied(self):
        self.signer.kimchi_ledger.path.write_bytes(b'not sqlite')
        acct=Recording()
        with self.assertRaises(g.GuardUnavailable): self.signer.kimchi_ledger.sign(acct,tx(value=1))
        self.assertEqual(acct.calls,[])
        self.assertFalse(self.signer.ledger.path.exists())

    def test_presign_failure_blocks_new_nonce(self):
        with self.assertRaises(TimeoutError):
            self.signer.kimchi_ledger.sign(Recording(fail=TimeoutError()),tx(value=1))
        self.assertEqual(self.rows()[0][1],'presign')
        with self.assertRaises(g.GuardRejected):
            g.Ledger(self.root,config=g.KIMCHI_CONFIG).sign(Recording(),tx(value=1,nonce=99))

    def test_two_os_processes_one_signature(self):
        count=self.root/'calls.txt'
        script='''import sys,time
sys.path[:0]=sys.argv[1:3]
import gas_budget_guard as g
from eth_account import Account
real=Account.create()
class A:
    address=real.address
    def sign_transaction(self,t):
        with open(sys.argv[4],'a') as f: f.write('x\\n')
        time.sleep(0.2)
        return real.sign_transaction(t)
while time.time()<float(sys.argv[5]): time.sleep(0.005)
tx=dict(chainId=450815,nonce=1,to='0x'+'22'*20,value=1,data=b'',gas=21000,gasPrice=1)
try:
    g.Ledger(sys.argv[3],config=g.KIMCHI_CONFIG).sign(A(),tx)
    print('ok')
except (g.GuardRejected,g.GuardUnavailable): print('rejected')
'''
        args=[sys.executable,'-c',script,str(ROOT),str(ROOT.parents[2]/'scripts/round4'),str(self.root),str(count),str(time.time()+1.5)]
        ps=[subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(2)]
        outs=[p.communicate(timeout=30) for p in ps]
        self.assertEqual(sum(o[0].strip()=='ok' for o in outs),1,outs)
        self.assertEqual(count.read_text().splitlines(),['x'])
        self.assertEqual(len(self.rows()),1)
        self.assertFalse(self.signer.ledger.path.exists())

    def test_startup_authority_narrow_exception(self):
        for expected in ('kimchi-one-unit-20261125-v1','safe_supply_kimchi','G02f9f99c','quantity 1',
                         'ADDITIONAL lifetime all-in cap of 20 tOKRW','storage due','maximum gas',
                         'food-aware selling/checkout path must be ready','UNKNOWN permanently blocks repayment',
                         'Do not execute safe_supply_one again','never migrate that authority to kimchi'):
            self.assertIn(expected,g.GUARD_NOTE)
        self.assertNotIn('Do not execute safe_supply_one or make any further purchase',g.GUARD_NOTE)
        self.assertNotIn('no-further-purchase restriction unchanged',g.GUARD_NOTE)

if __name__=='__main__': unittest.main()
