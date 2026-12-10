from pathlib import Path
from hashlib import sha256
def test(run,kit):
 b=Path('data/owner_code/shop_publicity.bodytest.py').read_bytes()
 assert sha256(b).hexdigest()=='2bac018a881a04456584f6c39273375604068bc8fb9fde479e462c00e825174d'
 n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)
