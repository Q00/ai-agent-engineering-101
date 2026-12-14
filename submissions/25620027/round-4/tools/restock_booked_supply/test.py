from collections import Counter
from logic import TV,orders,paying

def test(run,kit):
    row={'sku':TV,'status':'confirmed','qty':1,'slot':1,'at':0,'expires':100}
    assert not orders({'confirmed':row},{TV:{'sku':TV}},Counter(),set(),Counter(),[],1,2)
    assert not orders({'confirmed':{**row,'sku':'Gab7c8b3d'}},{'Gab7c8b3d':{}},Counter(),set(),Counter(),[],1,2)
    assert not paying({},None,'confirmed',1,2,1)
    assert run({},kit)['tv_max']==0
