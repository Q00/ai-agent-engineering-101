from pathlib import Path
from hashlib import sha256
import re

def customer_tag(name):
 if type(name) is str and 1<=len(name)<=100 and name==name.strip() and not re.search(r'[\x00-\x1f\x7f]',name):return {'claimed_name':name}
 return {}

b=Path('data/response_v12_logic.py').read_bytes()
if sha256(b).hexdigest()!='8138b56fd009b61980b243844da0d857a61e05113ed79c93d2ccf612904b4a33':raise ValueError('v12 archive mismatch')
s=b.decode();anchor=" e('def run(a,k):','def _core(a,k):')"
assert s.count(anchor)==1
fix=" e(\"digest=hashlib.sha256(j.encode()).hexdigest());save('checkout_locks'\",\"digest=hashlib.sha256(j.encode()).hexdigest(),**customer_tag(name));save('checkout_locks'\")\n"
exec(compile(s.replace(anchor,fix+anchor,1),'<reviewed-customer-log>','exec'),globals())