from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v9-reservation-status/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='97e25719553099b885986e73acfd122b864e8c0c7536fa0b179ef28f4ff9f0ee': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)