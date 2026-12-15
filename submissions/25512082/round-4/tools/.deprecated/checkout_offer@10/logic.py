from pathlib import Path
from hashlib import sha256
p='checkout-offer-runtime/v9-one-call/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='bbb55f1a300d31070a47966003c9bd454f35eb79547e2a331c7843e86cff9f3c': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)