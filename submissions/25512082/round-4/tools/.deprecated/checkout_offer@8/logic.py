from pathlib import Path

_src = Path('checkout-offer-runtime/v8-quote-evidence/logic.py').read_bytes()
exec(compile(_src, 'checkout-offer-runtime/v8-quote-evidence/logic.py', 'exec'), globals())

def run(args, kit):
    return _v7(args, kit)