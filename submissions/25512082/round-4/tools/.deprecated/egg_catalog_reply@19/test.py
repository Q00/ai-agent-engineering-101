from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v19-exact-checkout/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='1d6b00c0ebebb250046b7f934ecec4f0d311f20243e3552044335f80e7cc6cab': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)