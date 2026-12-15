from hashlib import sha256
from pathlib import Path
source = Path('customer-catalog-runtime/v4/test.py').read_bytes()
if sha256(source).hexdigest() != 'a28c08bf8ecf78cc0b63120f0220b20e934e22250b54d1625fcdbf0e42117ec6':
    raise ValueError('snapshot digest mismatch')
exec(compile(source, 'customer-catalog-runtime/v4/test.py', 'exec'))
# source defines def test(run, kit)
