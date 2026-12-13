from pathlib import Path
from hashlib import sha256
try:b=Path('data/owner_code/shop_bstep.body.py').read_bytes()
except OSError:b=b''
if sha256(b).hexdigest()=='4373fbf24fddef780a47e89ec2eb42dfca2cfa33cfab9eaff83d0a009b93e47a':exec(compile(b,'<shop_bstep>','exec'),globals())
else:
 def run(args,kit):return {'ok':False,'error':'library: shop_bstep body missing'}
