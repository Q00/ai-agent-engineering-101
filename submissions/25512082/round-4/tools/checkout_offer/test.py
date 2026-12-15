from pathlib import Path
from hashlib import sha256
p='checkout-offer-runtime/v10-loss-exception/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='c4a26c18a25b7f1ff2daa99640b6acdf753fc06679421a6dcdbc436bc848b07c': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)