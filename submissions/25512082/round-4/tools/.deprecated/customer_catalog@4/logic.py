from hashlib import sha256
from pathlib import Path
source = Path('customer-catalog-runtime/v4/logic.py').read_bytes()
if sha256(source).hexdigest() != 'bc75fc2735851c2a1990c75657c553c385b42674713fc15b6c221ab1b5f80762':
    raise ValueError('snapshot digest mismatch')
exec(compile(source, 'customer-catalog-runtime/v4/logic.py', 'exec'))
# source defines def run(args, kit)
