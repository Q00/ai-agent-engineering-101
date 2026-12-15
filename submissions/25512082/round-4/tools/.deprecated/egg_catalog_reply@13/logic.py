from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v13-first-reply/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='03acf5620600f231a785900deb5ee454b5c57e23a169efbd59da36407609f16c': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)