from pathlib import Path
from hashlib import sha256
def test(run,kit):
 b=Path('data/owner_code/shop_sale.bodytest.py').read_bytes()
 assert sha256(b).hexdigest()=='3d263b57e284d9a29b92bca6cfd28555a956e229d6bbfff0c56c385c39434d74'
 n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)
