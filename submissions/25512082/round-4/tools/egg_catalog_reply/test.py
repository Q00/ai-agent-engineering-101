from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v20-loss-policy/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='01b91ecd02ffb3bf62082f14603628ea268609637b7a5abe559a4ff3b8ba9e0f': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)