from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v10-purchase-language/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='abfd39b5729e35e670bf0c696badad82c302f3de4487a0d1e339b74d64219fa0': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)