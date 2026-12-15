"""Parent supplement: actual SDK Kit -> actual ephemeral Signer -> verifiable EIP191 JWT.
No real wallet/token, no market network, and no live financial state. Uses the unchanged production issuers.
"""
import json, os, sys, pathlib, unittest
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT.parents[2] / 'scripts/round4')]
import test_price_checkout as C
import forge_runner, agent_kit, maroo, market_kit

class RealSigning(C.Generic):
    def setUp(self):
        super().setUp()
        self.key = maroo.Wallet.generate()
        self.signer = agent_kit.Signer({'shop': self.key}, pathlib.Path(self.root))
        self.old_kit = C.Kit
        outer = self
        class SdkAdapter:
            testing, market, name, shop_url = False, 'https://market.test', 'kimchyoungman', 'https://shop.test'
            def __init__(self):
                perm = {'identity': ['shop'], 'wallet': ['sign_jwt'], 'write': [], 'network': [], 'pay_limit': 0}
                cap = outer.signer.grant('fixture_price_jwt', perm, 30)
                self.sdk = forge_runner.Kit({'signer': outer.signer.url, 'cap': cap,
                    'market': self.market, 'name': self.name, 'shop_url': self.shop_url,
                    'tokens': {'shop': 'fixture-token'}, 'entities': ['shop']}, perm, False)
                self.signed = []
            def token(self, role):
                return self.sdk.token(role)
            def sign_jwt(self, payload, role):
                jwt = self.sdk.sign_jwt(payload, role)
                verified = market_kit.jwt_payload(jwt, outer.key.address)
                if verified != payload:
                    raise AssertionError('actual SDK JWT payload/signature mismatch')
                self.signed.append(payload)
                return jwt
        C.Kit = SdkAdapter
    def tearDown(self):
        C.Kit = self.old_kit
        self.signer.http.shutdown()
        self.signer.http.server_close()
        super().tearDown()
    def test_real_jwt_prices_for_both_actual_issuers(self):
        self.good()
        self.activate()
        kimchi, signs = self.buy('real-sdk-k')
        self.assertEqual(kimchi.get('state'), 'completed', kimchi)
        token = kimchi['data']['checkout_jwt']
        self.assertEqual(len(token.split('.')), 3)
        payload = market_kit.jwt_payload(token, self.key.address)
        self.assertEqual((payload['price'], payload['claim'], payload['private']), (7300, 'C', True))
        tissue, signs = self.sell('real-sdk-t')
        self.assertEqual(tissue.get('state'), 'completed', tissue)
        token_t = tissue['data']['checkout_jwt']
        self.assertEqual(len(token_t.split('.')), 3)
        payload_t = market_kit.jwt_payload(token_t, self.key.address)
        self.assertEqual((payload_t['price'], payload_t['claim'], payload_t['private']), (9692, 'C', True))
        self.assertEqual(self.sell('real-sdk-t'), (tissue, []))
        self.assertEqual(self.buy('real-sdk-k'), (kimchi, []))

if __name__ == '__main__': unittest.main()
