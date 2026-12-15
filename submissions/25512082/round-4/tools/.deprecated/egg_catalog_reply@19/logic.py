from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v19-exact-checkout/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='8941ef17974368dfb6200b30199f5a19bbe8957681b78cdb7fe8dd353d9639b7': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)