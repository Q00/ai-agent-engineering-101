from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v4-conditional-lookup/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='40ffb6f0db481558f68e9953dfadb33b6eaf2ce965328a6dc899f005c8e2de1e': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)