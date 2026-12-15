from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v5-grade-query/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='6fef500ea02e5f57f7beeb50280d38a4fbafb6ede5448c929575290d765aece3': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)
