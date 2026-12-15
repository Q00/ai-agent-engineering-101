from hashlib import sha256
from pathlib import Path
source = Path('customer-catalog-runtime/test.py').read_bytes()
if sha256(source).hexdigest() != '49690b984ee45cbbb34c66d5e3e68c8658ba321921abd2686caa0e69b4071c6f':
    raise ValueError('snapshot digest mismatch')
exec(compile(source, 'customer-catalog-runtime/test.py', 'exec'))
# source defines def test(run, kit)