from pathlib import Path
from hashlib import sha256
s=Path('checkout-offer-runtime/v5-issue-buyer/regression.py').read_bytes()
if sha256(s).hexdigest()!='9ec7e1c70d4440e7b8ee9d7a8794a2b6614288b0e2d8323b1cfe806af493d9b4': raise ValueError('source digest mismatch')
exec(compile(s,'checkout-offer-runtime/v5-issue-buyer/regression.py','exec'))
# def test(run, kit)