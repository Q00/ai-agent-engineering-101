"""Parent-only verification. Fake stock/HTTP and ephemeral real EIP-191 keys; no live wallet or issuance."""
import base64, json, pathlib, tempfile
import audit_tools as a
from eth_account import Account
from eth_account.messages import encode_defunct

SCRATCH = pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')

def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()

class CryptoKit(a.Kit):
    def sign_jwt(self, payload, role):
        assert role == 'shop'
        self.signs += 1
        message = a.b64(canon({'alg': 'EIP191', 'typ': 'JWT'})) + '.' + a.b64(canon(payload))
        sig = Account.from_key(self.key).sign_message(encode_defunct(text=message)).signature
        jwt = message + '.' + a.b64(sig)
        assert Account.recover_message(encode_defunct(text=message), signature=sig) == Account.from_key(self.key).address
        return jwt

if __name__ == '__main__':
    path, version, sha = a.tool('kimchi_customer_checkout')
    key = bytes(Account.create().key)
    inv, cat = a.market()
    checks = {}
    live = a.ROOT / 'kimchi_checkout_state_v1.json'
    existed = live.exists()
    with tempfile.TemporaryDirectory(prefix='sealed-eip191-', dir=SCRATCH) as tmp:
        k = CryptoKit(key)
        args = {'task_id': 'parent-fixture-private', 'data': {'sku': a.SKU, 'private': False}}
        one = a.run_tool(path, tmp, a.Http(tmp, inv, cat), k, args)['data']['checkout_jwt']
        payload = a.decode(one)
        checks['fresh_real_eip191_signature_private_true'] = payload.get('private') is True
        two = a.run_tool(path, tmp, a.Http(tmp, inv, cat), k, args)['data']['checkout_jwt']
        checks['identical_retry_without_extra_real_signature'] = two == one and k.signs == 1
        head, body, sig = one.split('.')
        tampered = dict(payload, private=False)
        altered = head + '.' + a.b64(canon(tampered))
        signature = base64.urlsafe_b64decode(sig + '=' * (-len(sig) % 4))
        checks['privacy_bit_is_cryptographically_bound'] = Account.recover_message(encode_defunct(text=altered), signature=signature) != Account.from_key(key).address
    with tempfile.TemporaryDirectory(prefix='legacy-eip191-', dir=SCRATCH) as tmp:
        k = CryptoKit(key)
        args = {'task_id': 'parent-fixture-legacy', 'data': {'sku': a.SKU}}
        old = a.ROOT / 'tools/.deprecated/kimchi_customer_checkout@8/logic.py'
        original = a.run_tool(old, tmp, a.Http(tmp, inv, cat), k, args)['data']['checkout_jwt']
        state_path = pathlib.Path(tmp) / 'kimchi_checkout_state_v1.json'
        frozen = state_path.read_bytes()
        retried = a.run_tool(path, tmp, a.Http(tmp, inv, cat), k, args)['data']['checkout_jwt']
        checks['legacy_public_real_signed_jwt_and_state_unchanged'] = retried == original and 'private' not in a.decode(original) and state_path.read_bytes() == frozen and k.signs == 1
    checks['no_live_reservation_created'] = live.exists() == existed
    result = {'fixture_only': True, 'version': version, 'source_sha256': sha, 'checks': checks}
    (a.HERE / 'parent-eip191-result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
    assert all(checks.values())
