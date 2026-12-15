from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v7-request-keys/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='0e8bb8bbbb9f16b2f51eef7c3666cabaf4a4454ae712d0c500a9f34a6859f93c': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)