import unittest, importlib.util
from eth_abi import decode
from eth_utils import keccak
class IntentTest(unittest.TestCase):
    def test_exact_register_and_bounded_zero_value_intent(self):
        spec=importlib.util.find_spec('intent')
        self.assertIsNotNone(spec,'identity-only intent guard must exist before signing')
        import intent
        uri='data:application/json;base64,e30='
        data=intent.encode_registration(uri)
        self.assertEqual(data[:10],'0x'+keccak(text='register(string)')[:4].hex())
        self.assertEqual(decode(['string'],bytes.fromhex(data[10:])),(uri,))
        tx={'chainId':450815,'to':intent.REG,'value':0,'data':data,'nonce':0,'gas':100000,'gasPrice':1000000000}
        intent.validate(tx,uri,0)
        for key,value in [('chainId',1),('to','0x'+'11'*20),('value',1),('data','0x'),('nonce',1),('gas',10**18),('gasPrice',10**18)]:
            bad=dict(tx);bad[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):intent.validate(bad,uri,0)
        with self.assertRaises(ValueError):intent.validate(dict(tx,accessList=[]),uri,0)
    def test_amended_seven_token_cap_accepts_real_estimate_but_not_one_wei_more(self):
        import intent
        self.assertEqual(intent.BUDGET_WEI,7*10**18)
        uri='data:application/json;base64,e30='
        tx={'chainId':450815,'to':intent.REG,'value':0,'data':intent.encode_registration(uri),'nonce':0,'gas':702117,'gasPrice':9000000000000}
        intent.validate(tx,uri,0)
        intent.validate(dict(tx,gas=1,gasPrice=7*10**18),uri,0)
        with self.assertRaises(ValueError):intent.validate(dict(tx,gas=1,gasPrice=7*10**18+1),uri,0)
if __name__=='__main__':unittest.main(verbosity=2)
