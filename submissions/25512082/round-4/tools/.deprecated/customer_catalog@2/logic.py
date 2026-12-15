from hashlib import sha256
from pathlib import Path
source = Path('customer-catalog-runtime/v2/logic.py').read_bytes()
if sha256(source).hexdigest() != '872c1d9745fd2160cf9c79b62e630e781e04f3207910bf75b49473f92720434e':
    raise ValueError('snapshot digest mismatch')
exec(compile(source, 'customer-catalog-runtime/v2/logic.py', 'exec'))
# source defines def run(args, kit)
