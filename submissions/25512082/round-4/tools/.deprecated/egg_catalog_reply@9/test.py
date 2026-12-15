from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v9-purchase-qualification/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='d9c4d80df943ab9d0d1ec29bfe9530509bdc1b9988ec51cbcab35c89fa28fb6e': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)