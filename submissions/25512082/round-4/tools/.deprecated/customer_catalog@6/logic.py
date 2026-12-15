from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v6-meal-alias/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='0865a29d0182cc4f293895181fa60a319a9028b6e7c6afed1a131dde8f262399': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)