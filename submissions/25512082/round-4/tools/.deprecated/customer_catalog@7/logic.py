from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v7-request-keys/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='48a5f9360e652d2293d406382f04f87828a02cc6cf38fd0c4fd9a06ed7f02494': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)