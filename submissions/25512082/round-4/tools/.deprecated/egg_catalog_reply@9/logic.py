from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v9-purchase-qualification/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='6821220263252087c5f1d25a591269cb3e3a9d24288d165275e08ce6969bf65b': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)