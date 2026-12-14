from logic import clearance_fixture

def test(run,kit):
    expects={'regular':[],'requested':['c'],'declined':[],'thirty':[],'three_hours':['c'],'ab':['b']}
    assert clearance_fixture()==expects
    assert run({},kit)==expects
