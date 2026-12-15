from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v20-loss-policy/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='f5a16e031092bb76d5c49c0d63e5eac4208215221dae802767791f5f4d7d979c': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)