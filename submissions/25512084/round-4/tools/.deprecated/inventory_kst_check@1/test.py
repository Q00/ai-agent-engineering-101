from logic import rows
def test(run,kit):
    assert rows([{'sku':'G1','unit':'u','grade':'C','expires_at':0},{'sku':'G2'}],'g1')==[{'unit':'u','grade':'C','expires_kst':'1970-01-01T09:00:00+09:00'}]
    assert rows([{'sku':'G1','expires_at':None}],'g1')[0]['expires_kst'] is None
    return True