from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v12-direct-checkout/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='072b5e39c7d04565e309672d808f779e914cd54b534bde16119952d6ae805754': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)