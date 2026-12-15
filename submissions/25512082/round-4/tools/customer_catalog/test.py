from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v11-fallback/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='2cf1e47a776be166fefc9acc507be55bcc3c53776ddc4e285230acfeb4f65088': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)