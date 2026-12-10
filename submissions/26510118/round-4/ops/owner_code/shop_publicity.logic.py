from pathlib import Path
from hashlib import sha256
try:b=Path('data/owner_code/shop_publicity.body.py').read_bytes()
except OSError:b=b''
if sha256(b).hexdigest()=='4ca8566b78b5a8dc50f1e9f6e8ae2d0215070569ef471006c9ecd57a22d78f24':exec(compile(b,'<shop_publicity>','exec'),globals())
else:
 def run(args,kit):return {'ok':False,'error':'shop_publicity body missing'}
