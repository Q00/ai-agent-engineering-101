from pathlib import Path
from hashlib import sha256
for n,h in (('shop_core_a','0eb031e212d6d49ea3d6cb7038eb116e77de47f94f7917d2b2c5785bc2714576'),('shop_core_b','2d88d92019916448623a77d7338cecc1e79b02f8cb30430aba15bf977cdf15a6')):
 b=Path('tools/'+n+'/logic.py').read_bytes()
 if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')
 exec(compile(b,'<'+n+'>','exec'),globals())
def run(args,kit):return _core(args,kit)
