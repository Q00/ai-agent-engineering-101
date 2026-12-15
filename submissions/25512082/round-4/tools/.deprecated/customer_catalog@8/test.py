from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v8-meal-expiry/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='81c9ce3baf9a3d8e4cb58e19f7e0bd2a35ea8f1e3216c77d0bc4611d7e5db026': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)