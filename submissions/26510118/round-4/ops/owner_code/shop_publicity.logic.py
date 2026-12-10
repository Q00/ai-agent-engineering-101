from pathlib import Path
from hashlib import sha256
try:b=Path('data/owner_code/shop_publicity.body73.py').read_bytes()
except OSError:b=b''
if sha256(b).hexdigest()=='00e7fe83d63116495029ba3d33367a408fd579102bfca069c1086ee04dc9a8d9':exec(compile(b,'<shop_publicity>','exec'),globals())
else:
 def run(args,kit):return {'ok':False,'error':'shop_publicity body missing'}
