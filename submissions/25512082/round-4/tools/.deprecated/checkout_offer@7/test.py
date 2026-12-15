from pathlib import Path
from hashlib import sha256
s=Path('checkout-offer-runtime/v7-confirmed-commit/test.py').read_bytes()
if sha256(s).hexdigest()!='210d1f6fe812ed10a70c7cf0bfe2c4b031a641e72b57f37b4d4240ccd2f63b05': raise ValueError('source digest mismatch')
exec(compile(s,'checkout-offer-runtime/v7-confirmed-commit/test.py','exec'))
# def test(run, kit)