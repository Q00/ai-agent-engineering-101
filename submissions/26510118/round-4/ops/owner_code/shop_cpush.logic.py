from pathlib import Path
from hashlib import sha256
try:b=Path('data/owner_code/shop_cpush.body.py').read_bytes()
except OSError:b=b''
if sha256(b).hexdigest()=='5d7b224086b99f31665864ef169d5cfc63dafcd24527afa896e097abc8bc7c8a':exec(compile(b,'<shop_cpush>','exec'),globals())
else:
 def run(args,kit):return {'ok':False,'error':'library: shop_cpush body missing'}
