from pathlib import Path
from hashlib import sha256
p='checkout-offer-runtime/v9-one-call/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='aa3b60e0e5f58d2358ed693020c36252d8a3782c0d5694f3f9e72ff679a14aca': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)