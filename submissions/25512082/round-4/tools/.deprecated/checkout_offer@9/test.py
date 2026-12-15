from pathlib import Path
from hashlib import sha256
p='checkout-offer-runtime/v8-quote-evidence/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='7726dbaf693180f154fc4b0f03e0392acbd748126694a0b8dcc3a18cb9af397b': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)