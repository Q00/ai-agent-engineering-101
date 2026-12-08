from pathlib import Path
from hashlib import sha256
def test(run,kit):
 b=Path('data/owner_code/shop_response.bodytest.py').read_bytes()
 assert sha256(b).hexdigest()=='75023b7395a881a6faa8f56216feaaf6577c8f7b90f1cb6f2f558b4174bcbfce'
 n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)
