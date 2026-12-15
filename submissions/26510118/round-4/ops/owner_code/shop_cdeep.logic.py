from pathlib import Path
from hashlib import sha256
try:b=Path('data/owner_code/shop_cdeep.body.py').read_bytes()
except OSError:b=b''
if sha256(b).hexdigest()=='f4e5c63afcc60b3b1f4a7819819dff9f860307856c43a7f821cf8d318757a13e':exec(compile(b,'<shop_cdeep>','exec'),globals())
else:
 def run(args,kit):return {'ok':False,'error':'library: shop_cdeep body missing'}
