from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v2-bounded-lookup/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='81b0b9c7d9bb9c28577acb126e920548d2107405177afb33ee3201c2a5bc1c9f': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)