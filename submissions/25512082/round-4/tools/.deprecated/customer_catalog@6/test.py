from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v6-meal-alias/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='7198dbe850e3e433c3ff393be99b7fa63eb87bfaed2712cd337594c0bf43631d': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)