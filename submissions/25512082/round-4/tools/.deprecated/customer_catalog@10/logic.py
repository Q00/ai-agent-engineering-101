from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v10-unit-status/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='f3748ee5907235dca8916eb4dde52c023c7ee12067ab4ba03a73bdd1db934e90': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)