from hashlib import sha256
from pathlib import Path
source = Path('customer-catalog-runtime/logic.py').read_bytes()
if sha256(source).hexdigest() != '14c91fee639b7553f942e64e198a3e9ba25fcdb54eb442593f0c7fc4b64ee5b4':
    raise ValueError('snapshot digest mismatch')
exec(compile(source, 'customer-catalog-runtime/logic.py', 'exec'))
# source defines def run(args, kit)