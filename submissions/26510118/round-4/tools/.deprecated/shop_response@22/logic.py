from pathlib import Path
from hashlib import sha256
for n,h in (('shop_core_a','0eb031e212d6d49ea3d6cb7038eb116e77de47f94f7917d2b2c5785bc2714576'),('shop_core_b4','c57b458869a160250f74acb6ba7cf864ba7ae53093b530be95ea7a20e8bc56ec'),('shop_trial_price','c44c6d584f9377e3a36411c7aca82967f24b9a8a06ef8ea61fd200d0b7f3e784'),('shop_understand','43acc3934f3c0e59a20beeb4bfbf75fd05954d87b2bf320956b172b866b3e3a6')):
 b=Path('tools/'+n+'/logic.py').read_bytes()
 if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')
 exec(compile(b,'<'+n+'>','exec'),globals())
def run(args,kit):return _core(args,kit)
