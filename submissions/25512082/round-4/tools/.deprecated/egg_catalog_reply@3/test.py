from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v3-mixed-lookup/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='856c0d8631fa0a5fdb0cba0d8caac3c5ecae8cd9e4df3076c9402165833f10de': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)