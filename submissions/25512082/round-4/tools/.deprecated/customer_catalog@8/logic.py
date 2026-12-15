from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v8-meal-expiry/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='d26abda408701bec0a09dd1b40107fcb516fbcbaa3714425e20a537f9ff21ba0': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)