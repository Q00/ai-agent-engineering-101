from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v16-stock-match/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='e8e311f67f23b1701662108f77c2027abee675d22c9a40f433c78bda672a4545': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)