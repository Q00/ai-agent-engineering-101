from pathlib import Path
from hashlib import sha256
s=Path('checkout-offer-runtime/v6-verified-issue/test.py').read_bytes()
if sha256(s).hexdigest()!='e6e355dc9dea6bbd7f4bfa5428ea9d933e5f57f3d13266b0a6333d9b4a62b704': raise ValueError('source digest mismatch')
exec(compile(s,'checkout-offer-runtime/v6-verified-issue/test.py','exec'))
# def test(run, kit)