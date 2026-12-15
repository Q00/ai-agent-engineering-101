from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v17-name-redeliver/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='c3f6bfd9156a5fda79b0e30c843bd4da4975bc5cf2fd38a26cb28fb6c2c65e98': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)