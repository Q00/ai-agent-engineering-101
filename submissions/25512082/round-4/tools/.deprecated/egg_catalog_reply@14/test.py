from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v14-plain-data/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='44ee085ba6857b7a28d34350ac352a6aeca7d21f0fe2e524c29a8c5053e872ef': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)