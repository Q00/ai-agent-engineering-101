from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v7-reservation-recovery/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='be98623e5d67c5e0f0027da30300979064f496ac92722a51c33a2c954d7683d0': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)