from pathlib import Path
from hashlib import sha256

_source = Path('inventory-lookup-runtime/v2-id-guard/logic.py').read_bytes()
if sha256(_source).hexdigest() != 'b41c4fe0da85bd22a21759dd69cda2c37553714b650073633d8a982c38f0c250':
    raise ValueError('source digest mismatch')
_ns = {}
exec(compile(_source, 'inventory-lookup-runtime/v2-id-guard/logic.py', 'exec'), _ns)
summarize_inventory = _ns['summarize_inventory']

# Expose the validated implementation's helpers in this module's globals for the supplied test.
def run(args, kit):
    return _ns['run'](args, kit)
