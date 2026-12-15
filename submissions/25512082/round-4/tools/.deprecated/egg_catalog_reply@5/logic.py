from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v5-single-serving/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='620f4b02d12de1fd3ddefd728980c8226a1e3d482503caf2c3dcb77706a9cd62': raise ValueError('source digest mismatch')
ns={}
exec(compile(s,p,'exec'),ns)
invoke=ns['run']
def run(args, kit):
    return invoke(args, kit)