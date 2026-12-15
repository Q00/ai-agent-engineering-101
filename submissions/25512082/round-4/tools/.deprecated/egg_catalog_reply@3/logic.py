from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v3-mixed-lookup/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='8d203adae34e8de3533d4eec58a1e4f38ae504f96a0dfa43550403cc70a69a2d': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)