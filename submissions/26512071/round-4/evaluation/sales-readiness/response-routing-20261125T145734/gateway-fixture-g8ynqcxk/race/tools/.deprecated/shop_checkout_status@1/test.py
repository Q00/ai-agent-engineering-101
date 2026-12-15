import json, tempfile, os

def test(run, kit):
    # Production handler must fail closed when the authenticated inventory schema is unavailable.
    with tempfile.TemporaryDirectory() as d:
        old=os.getcwd(); os.chdir(d)
        try:
            x=run({'order':{'id':'o1'},'sku':'S','price':1,'unit':'u'},kit)
            assert x.get('state')=='rejected'
        finally: os.chdir(old)
