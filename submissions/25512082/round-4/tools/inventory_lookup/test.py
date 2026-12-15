from pathlib import Path
from hashlib import sha256

def test(run, kit):
    source = Path('inventory-lookup-runtime/v2-id-guard/test.py').read_bytes()
    if sha256(source).hexdigest() != 'aaafd731eeafcb1baf46e123235d836778d320c947e511a6c362aaf8dbd9a212':
        raise ValueError('source digest mismatch')
    ns = {}
    exec(compile(source, 'inventory-lookup-runtime/v2-id-guard/test.py', 'exec'), ns)
    return ns['test'](run, kit)
