from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v8-stock-conditional/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='9a0f03161905c8507a1e308e28a27f9f6786f7b3e3a66862f176172910500af5': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)
