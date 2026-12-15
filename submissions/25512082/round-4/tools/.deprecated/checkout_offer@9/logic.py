from pathlib import Path
from hashlib import sha256
p='checkout-offer-runtime/v8-quote-evidence/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='18d9bdba897b25f624e4f181120e3c81a682632d2f01133a082a00d4520f4033': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)