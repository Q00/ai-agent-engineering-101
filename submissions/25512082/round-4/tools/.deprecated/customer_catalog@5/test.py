from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v5-grade-query/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='9ce190d16d8da45a683b175c576f1dbf35b0ffedfc92efdb27d5c31855a56e86': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
verify=ns['test']
def test(run, kit):
    return verify(run, kit)