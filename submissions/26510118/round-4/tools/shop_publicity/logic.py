from pathlib import Path
from hashlib import sha256
try:b=Path('data/owner_code/shop_publicity.body74.py').read_bytes()
except OSError:b=b''
if sha256(b).hexdigest()=='e163cbfd1e09aefb433b9bf48c6ff89c6da8572b61eef00b6457644e0081dc03':exec(compile(b,'<shop_publicity>','exec'),globals())
else:
 def run(args,kit):return {'ok':False,'error':'shop_publicity body missing'}
