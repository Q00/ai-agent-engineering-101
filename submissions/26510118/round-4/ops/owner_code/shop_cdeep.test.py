from pathlib import Path
from hashlib import sha256
def test(run,kit):
 b=Path('data/owner_code/shop_cdeep.bodytest.py').read_bytes()
 assert sha256(b).hexdigest()=='0ff95dc9cad3dcd0d11189b657b7ab462a158436f352cea7130e2d8bd46df14d'
 n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)
