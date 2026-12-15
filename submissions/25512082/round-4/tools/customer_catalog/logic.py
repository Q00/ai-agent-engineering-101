from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v11-fallback/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='0114414a6a32bcabe996e372878aa7fc76a0fdd58d45acda56240d70e73b4627': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)