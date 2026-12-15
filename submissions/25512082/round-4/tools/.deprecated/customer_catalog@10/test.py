from pathlib import Path
from hashlib import sha256
p='customer-catalog-runtime/v10-unit-status/test.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='7d4a33dda22623a790974d035335f57847fb1ffda4fb8ef4dc3dea9a949f354c': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def test(run, kit)