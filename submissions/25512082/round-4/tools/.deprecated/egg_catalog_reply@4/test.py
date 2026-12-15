from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v4-conditional-lookup/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='8f2cdc0ab46da616f7eb5cf7ff8b5a6b537ea8c7ff31654f347eeef970794816': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)