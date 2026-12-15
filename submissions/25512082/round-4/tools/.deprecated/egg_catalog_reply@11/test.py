from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v11-inbox-redeliver/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='6d6595aa4487b386761cec3b6984e9b2c6d3e08ac7865bd861edf6fef75b2b85': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)