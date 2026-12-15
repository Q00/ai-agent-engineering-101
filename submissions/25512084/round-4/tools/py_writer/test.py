import os
def test(run,kit):
    r=run({'path':'data/_t.py','text':'a=1\n','mode':'w'},kit)
    assert r['size']==4
    r=run({'path':'data/_t.py','text':'b=2\n'},kit)
    assert r['size']==8 and r['tail'].endswith('b=2\n')
    os.remove('data/_t.py')
