from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v2-bounded-lookup/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='70ea3603435ad1fc01d9d22b4d9e39f2caa772b9b62e26bc36e7e21b54f1aca7': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['test']
def test(run, kit):
    return invoke(run, kit)