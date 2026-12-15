from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v9-reservation-status/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='402ca8059c05f3f196a459d6e1fef87dce165c709d58c198df0cb3df4bfb93c9': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)