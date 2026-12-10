from pathlib import Path
from hashlib import sha256
def test(run,kit):
 b=Path('data/owner_code/shop_publicity.bodytest73.py').read_bytes()
 assert sha256(b).hexdigest()=='5a088c4f9a67960a31eb994984e829b9d0c3937adeaff3be1114adf174ce3b42'
 n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)
