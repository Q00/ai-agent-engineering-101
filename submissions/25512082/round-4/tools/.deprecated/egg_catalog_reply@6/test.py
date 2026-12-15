from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v6-partial-lookup/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='0e571f3a5870df815246b4e27ec472dd8f743a38ce9639fd419698bb54b51c1d': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)