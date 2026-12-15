from hashlib import sha256
from pathlib import Path
source = Path('customer-catalog-runtime/v2/test.py').read_bytes()
if sha256(source).hexdigest() != 'b99a1dce1c080a3d603bba175298611b4893662daa19f2eaa63bb4afb3cb196c':
    raise ValueError('snapshot digest mismatch')
exec(compile(source, 'customer-catalog-runtime/v2/test.py', 'exec'))
# source defines def test(run, kit)
