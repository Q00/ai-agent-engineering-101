from pathlib import Path
from hashlib import sha256
def test(run,kit):
 b=Path('data/owner_code/shop_cpush.bodytest.py').read_bytes()
 assert sha256(b).hexdigest()=='292e66c2dbfd6504d595fb15ec9aedeb1a57f6a05b92a82d6a70867535820a0c'
 n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)
