from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v11-inbox-redeliver/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='f33b101256994b5e37b563294a9b1153d8097d1a2ab22a03b2dd23ad64510de5': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)