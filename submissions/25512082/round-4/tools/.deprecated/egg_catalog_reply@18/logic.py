from pathlib import Path
from hashlib import sha256
p='a2a-catalog-runtime/v17-name-redeliver/logic.py'
s=Path(p).read_bytes()
if sha256(s).hexdigest()!='bfe48a88d0fd008bea9471a1df818e6cb0091220ce08f645491169bd11a3842a': raise ValueError('digest')
exec(compile(s,p,'exec'))
# def run(args, kit)