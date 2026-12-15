import base64,json
from logic import dec,norm,HEAD

def test(run,kit):
 assert norm('https://example.org/.well-known/agent-card.json/')=='https://example.org'
 assert json.loads(dec(base64.urlsafe_b64encode(json.dumps(HEAD).encode()).decode().rstrip('=')))==HEAD
 try:
  from eth_account import Account
  from eth_account.messages import encode_defunct
 except ImportError:return
 from logic import recover
 enc=lambda b:base64.urlsafe_b64encode(b).decode().rstrip('=')
 a=Account.from_key(bytes.fromhex('00'*31+'01'));m=enc(json.dumps(HEAD).encode())+'.'+enc(b'{}');s=a.sign_message(encode_defunct(primitive=m.encode())).signature
 assert recover(m+'.'+enc(s))==a.address.lower()