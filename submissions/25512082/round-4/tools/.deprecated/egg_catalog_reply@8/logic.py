from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v8-stock-conditional/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='82d471962566ea1c8ac4623732305dcb7d5e9f44fb27daf180332943f5b6f59f': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)
