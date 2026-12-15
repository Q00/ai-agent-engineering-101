from logic import stamp,unpack
def test(run,kit):
    assert stamp(1796775697).startswith('2026-12-09T09:21:') and stamp(1797523084).startswith('2026-12-18T00:58:')
    assert stamp('2026-12-17T15:58:04Z')=='2026-12-18T00:58:04+09:00'
    assert unpack({'body':{'items':[{'sku':'G1'}]}})==[{'sku':'G1'}]
    assert stamp(None) is None
    return True