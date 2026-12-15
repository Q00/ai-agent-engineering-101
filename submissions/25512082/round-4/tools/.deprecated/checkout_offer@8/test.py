from pathlib import Path

def test(run, kit):
    s=Path('checkout-offer-runtime/v8-quote-evidence/test.py').read_bytes()
    g={'run':run,'kit':kit}
    exec(compile(s,'checkout-offer-runtime/v8-quote-evidence/test.py','exec'),g)
    return g['test'](run,kit)