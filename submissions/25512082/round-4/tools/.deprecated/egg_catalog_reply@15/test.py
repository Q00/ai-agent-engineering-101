from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v15-request-is-purchase/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='0705e214c1bc77d4c0f722b59c6caab59bd1c441c480ba1a615750c972ad9b6b': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)