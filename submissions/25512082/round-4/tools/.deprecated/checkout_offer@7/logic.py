from pathlib import Path
from hashlib import sha256
s=Path('checkout-offer-runtime/v7-confirmed-commit/logic.py').read_bytes()
if sha256(s).hexdigest()!='a18564cb4052cae353832a4ddb7a6c4236f71e2505a31394d912d2e874d1fbf8': raise ValueError('source digest mismatch')
exec(compile(s,'checkout-offer-runtime/v7-confirmed-commit/logic.py','exec'))
# def run(args, kit)