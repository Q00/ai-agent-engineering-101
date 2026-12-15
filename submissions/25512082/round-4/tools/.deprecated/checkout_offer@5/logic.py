from pathlib import Path
from hashlib import sha256
s=Path('checkout-offer-runtime/v5-issue-buyer/logic.py').read_bytes()
if sha256(s).hexdigest()!='5280863d10e647b6739310d2218a8a72715764631c66d04cf57ec14dc788bc83': raise ValueError('source digest mismatch')
exec(compile(s,'checkout-offer-runtime/v5-issue-buyer/logic.py','exec'))
# def run(args, kit)