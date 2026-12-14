from logic import model_card, short_request

def test(run, kit):
    assert short_request('  두부 두 모. \n 두부 두 모. 김치는 빼 주세요.')=='두부 두 모. 김치는 빼 주세요.'
    assert model_card({'top3_skus':['G12345678'],'due':['G12345678'],'conds':{'small':{}},'never_c':True})=={'s':['G12345678'],'d':['G12345678'],'p':1,'c':1}
