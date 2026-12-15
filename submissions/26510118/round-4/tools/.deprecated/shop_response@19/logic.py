from pathlib import Path
from hashlib import sha256
for n,h in (('shop_core_a','0eb031e212d6d49ea3d6cb7038eb116e77de47f94f7917d2b2c5785bc2714576'),('shop_core_b3','fd17bcc8d3f2832252b3b7ee1951500609d7e9ff95fe8963435c6fa6c60a945c')):
 b=Path('tools/'+n+'/logic.py').read_bytes()
 if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')
 exec(compile(b,'<'+n+'>','exec'),globals())
def run(args,kit):return _core(args,kit)
