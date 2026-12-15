from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v15-request-is-purchase/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='e0661cf3296c7f13f8e473179d9e3343f66c951cbdee73fa58873a0dbe45f8d2': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)