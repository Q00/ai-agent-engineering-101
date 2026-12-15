from hashlib import sha256
from pathlib import Path
source = Path('customer-catalog-runtime/v3/test.py').read_bytes()
if sha256(source).hexdigest() != '8ab1102ee92ec810dd54234eca26df9214c33ecaeffc50794a28403adae44ef8':
    raise ValueError('snapshot digest mismatch')
exec(compile(source, 'customer-catalog-runtime/v3/test.py', 'exec'))
# source defines def test(run, kit)
