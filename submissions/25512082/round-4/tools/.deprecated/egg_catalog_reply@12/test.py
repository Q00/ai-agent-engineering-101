from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v12-direct-checkout/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='9ec20e97cc694d410fbc8c075f82eff6b9ac11714f8c9b3fda16dab5272b126e': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)