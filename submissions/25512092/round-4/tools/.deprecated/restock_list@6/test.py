import time
def test(f,k):
    r=f({'items':[],'max_spend':30000,'_inventory':[],'_reserved':{}},k)
    assert r['ok']