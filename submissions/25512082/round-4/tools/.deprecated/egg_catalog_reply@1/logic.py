from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v1/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='12c9a9e32bebf895b2f2e4af66b16dcd44a9a6c203b68f221df7925a18687c11': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)