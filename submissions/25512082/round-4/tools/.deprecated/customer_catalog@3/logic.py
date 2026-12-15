from hashlib import sha256
from pathlib import Path
source = Path('customer-catalog-runtime/v3/logic.py').read_bytes()
if sha256(source).hexdigest() != '256cb1566ff9fdd2bcc94191cb4003c1ea60b9f68879bc42a26d61e6d44b5616':
    raise ValueError('snapshot digest mismatch')
exec(compile(source, 'customer-catalog-runtime/v3/logic.py', 'exec'))
# source defines def run(args, kit)
