from logic import connected,run as contract

def test(run,kit):
    assert callable(connected) and contract({},kit)['hold_seconds']==1500
