def test(run, kit):
    assert run({'text':'구매합니다','data':{'checkout':False,'sku':'Gca5eec8c'}}, kit).get('defer') is True
    assert run({'text':'문의','data':{'checkout':True,'sku':'bad'}}, kit).get('defer') is True
    assert run({'text':'결제','data':{'checkout':True,'sku':'Gca5eec8c','qty':2}}, kit).get('defer') is True
