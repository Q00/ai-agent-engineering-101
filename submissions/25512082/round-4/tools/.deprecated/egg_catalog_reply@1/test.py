from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v1/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='ab4b53f5197e3c5fb389c2b116801685d8582c9d8470a7c8b63a72d792d0164e': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
verify=ns['test']
def test(run, kit):
    return verify(run, kit)