import unittest,importlib.util
from eth_abi import encode
from eth_utils import keccak
from probe import OWNER,REG
class ReceiptTest(unittest.TestCase):
    def test_official_registered_event_exact_owner_uri_and_emitter(self):
        self.assertIsNotNone(importlib.util.find_spec('receipt_guard'),'receipt guard required')
        from receipt_guard import registered
        uri='data:application/json;base64,e30='
        log={'address':REG,'topics':['0x'+keccak(text='Registered(uint256,string,address)').hex(),hex(123),'0x'+OWNER[2:].lower().zfill(64)],'data':'0x'+encode(['string'],[uri]).hex()}
        receipt={'status':'0x1','logs':[log]}
        self.assertEqual(registered(receipt,uri,OWNER),123)
        for bad in [dict(receipt,status='0x0'),dict(receipt,logs=[dict(log,address='0x'+'11'*20)]),dict(receipt,logs=[log,log])]:
            with self.assertRaises(ValueError):registered(bad,uri,OWNER)
        with self.assertRaises(ValueError):registered(receipt,uri+'x',OWNER)
        with self.assertRaises(ValueError):registered(receipt,uri,'0x'+'11'*20)
if __name__=='__main__':unittest.main(verbosity=2)
