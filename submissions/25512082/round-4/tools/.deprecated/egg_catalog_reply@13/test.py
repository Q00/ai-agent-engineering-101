from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v13-first-reply/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='fd23eb140c1312bf14e932ba1c346ce4e205ff22fe0332007e3509536045b7ef': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)