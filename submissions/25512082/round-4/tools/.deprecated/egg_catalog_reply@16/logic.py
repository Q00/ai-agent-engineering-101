from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v16-stock-match/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='c28ad62c02a66c38b28b32ca57ca5559c32c0c3c767876419210fdbdc3071a99': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)