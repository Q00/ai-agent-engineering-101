from pathlib import Path
from hashlib import sha256
p='checkout-offer-runtime/v10-loss-exception/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='082cc727e34ac6298f9f142a85ac665ae7058f87ee0d0036f10af3f00d4e7040': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)