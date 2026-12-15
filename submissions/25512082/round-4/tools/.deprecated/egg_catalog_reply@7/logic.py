from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v7-reservation-recovery/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='40babdc2ce5b2f3123cb1c8ea69b35cc00c6aaa48eec7806d4342befcd779275': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)