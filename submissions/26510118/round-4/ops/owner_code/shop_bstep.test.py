from pathlib import Path
from hashlib import sha256
def test(run,kit):
 b=Path('data/owner_code/shop_bstep.bodytest.py').read_bytes()
 assert sha256(b).hexdigest()=='a65de8334b1c7a76e168f0e3216244a230f8da3123b5ae5a955d97f23eac57c0'
 n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)
