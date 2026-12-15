import os, tempfile, json

def test(run, kit):
    with tempfile.TemporaryDirectory() as d:
        old=os.getcwd(); os.chdir(d)
        try:
            x=run({'order':{'id':'o1'},'sku':'S','price':1,'unit':'u'},kit)
            assert x.get('state')=='rejected', (x, getattr(kit,'signs',None))
        finally: os.chdir(old)
