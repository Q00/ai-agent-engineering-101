from logic import clean_prices,rice_conditions,MINIMUM_GRADE
def test(run,kit):
    assert clean_prices('C등급 10,305원\n(B등급 16,302원)')=='C등급 10,305원'
    unit={'sku':'G0467ce40','unit':'rice','name':'햅쌀 5kg','kind':'food',
          'grade':'C','expires_at':600000,'list_price':30000}
    lines,checks=rice_conditions([unit],MINIMUM_GRADE.search('쌀 B등급 이상'),
                                 lambda _: {'price':10305,'floor':1000},100,{},None)
    assert 'B등급 이상' in lines[0] and 'C등급' in lines[1] and '10,305원' in lines[1]
    assert checks[0]['reason']=='conditions'
    assert run({},kit)['purpose']=='authenticated stock and final reply consistency'
