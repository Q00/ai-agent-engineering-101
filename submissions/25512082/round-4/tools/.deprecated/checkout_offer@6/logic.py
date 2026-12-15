from pathlib import Path
from hashlib import sha256
s=Path('checkout-offer-runtime/v6-verified-issue/logic.py').read_bytes()
if sha256(s).hexdigest()!='8ce33b9cc777f362849a3b6c9b1de98f4c8267296f4be84fbc56ff984d0fd89f': raise ValueError('source digest mismatch')
exec(compile(s,'checkout-offer-runtime/v6-verified-issue/logic.py','exec'))
# def run(args, kit)