from pathlib import Path
from hashlib import sha256
try:b=Path('data/owner_code/shop_sale.body.py').read_bytes()
except OSError:b=b''
if sha256(b).hexdigest()=='5cd60dd82d72667470a9bc72d1ee5156072f953dda19b0dcededde57c7cef48a':exec(compile(b,'<shop_sale>','exec'),globals())
else:
 def run(args,kit):return {'ok':False,'error':'library: shop_sale body missing'}
