from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v14-plain-data/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='3f62fdb6e2060fc0854cc4d268006b3ee262beed18c6c5ba9596c6565d735c2c': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)