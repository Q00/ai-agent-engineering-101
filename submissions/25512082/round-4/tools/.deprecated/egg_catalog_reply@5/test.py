from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v5-single-serving/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='375bc47b20063768a93c05f33c25bc47f3876ce2c418ffe6782199d006ce244e': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)