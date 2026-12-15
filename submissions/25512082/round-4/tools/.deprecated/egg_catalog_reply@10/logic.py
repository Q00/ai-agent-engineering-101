from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v10-purchase-language/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='4d54a66ab6bfcf8dfaf5f3b6c30ae2e3a1d40fde6a769459cb48445c54c91737': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)