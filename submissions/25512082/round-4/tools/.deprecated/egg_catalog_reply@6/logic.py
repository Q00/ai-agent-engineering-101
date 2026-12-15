from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v6-partial-lookup/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='76a7be82e50244217e36ebd324932d90b31fac61db7959b7389d8b8fe584ea77': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)